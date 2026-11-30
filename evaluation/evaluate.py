"""Evaluation pipeline: run questions.json against the chat API and score answers.

Usage: python -m evaluation.evaluate
Scores per question: keyword_recall (share of expected keywords found in the
answer) and has_sources (1 if sources were returned when expected).
With LANGFUSE_ENABLED=true each question is traced and scored in Langfuse.
"""
import json
import sys
from pathlib import Path

import httpx

from config import Config

QUESTIONS_FILE = Path(__file__).parent / "questions.json"


def score(item: dict, result: dict) -> dict:
    answer = result.get("answer", "").lower()
    keywords = item.get("expected_keywords", [])
    recall = sum(k.lower() in answer for k in keywords) / len(keywords) if keywords else 1.0
    has_sources = float(bool(result.get("sources")) or not item.get("expect_sources"))
    return {"keyword_recall": recall, "has_sources": has_sources}


def get_langfuse(config: Config):
    if not config.LANGFUSE_ENABLED:
        return None
    from langfuse import Langfuse  # imported lazily: optional when disabled

    return Langfuse(
        host=config.LANGFUSE_HOST,
        public_key=config.LANGFUSE_PUBLIC_KEY,
        secret_key=config.LANGFUSE_SECRET_KEY,
    )


def run() -> int:
    config = Config()
    langfuse = get_langfuse(config)
    items = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
    totals = {"keyword_recall": 0.0, "has_sources": 0.0}

    for i, item in enumerate(items):
        # fresh conversation per question so history does not leak between cases
        payload = {"question": item["question"], "conversation_id": f"eval-{i}"}
        resp = httpx.post(config.EVAL_API_URL, json=payload, timeout=120)
        resp.raise_for_status()
        result = resp.json()
        scores = score(item, result)

        if langfuse:
            with langfuse.start_as_current_span(name="eval-question", input=item["question"]) as span:
                span.update(output=result.get("answer"), metadata={"model": config.MODEL})
                for name, value in scores.items():
                    span.score(name=name, value=value)

        for name, value in scores.items():
            totals[name] += value
        print(f"{scores}  {item['question']}")

    avg = {k: round(v / len(items), 3) for k, v in totals.items()}
    print(f"\nAverage over {len(items)} questions: {avg}")
    if langfuse:
        langfuse.flush()
        print(f"Traces sent to Langfuse at {config.LANGFUSE_HOST}")
    # CI gate: fail the run when answers drop below the minimum keyword recall
    return 0 if avg["keyword_recall"] >= config.EVAL_MIN_SCORE else 1


if __name__ == "__main__":
    sys.exit(run())
