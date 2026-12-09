"""Evaluation pipeline: run questions.json against the chat API and report the results.

Usage: python -m evaluation.evaluate [--baseline]
       python -m evaluation.evaluate --configs 400:3,800:5,1200:5 [--baseline]

--configs compares chunk_size:top_k pairs. Each one indexes DOCUMENTS_DIRECTORY
into its own temporary database, so no server and no re-upload are needed.

--baseline also asks the same questions to the bare model (no documents, no tools),
so the report compares RAG against it.

Metrics per question:
  keyword_recall  share of expected_keywords in the answer
                  (with expect_refusal: 1 if the answer says it was not found, else 0)
  source_ok       1 if expected_source (and expected_page) is among the document
                  sources; not scored for questions without expected_source
  seconds         response time

The table is written to evaluation/results.md. With LANGFUSE_ENABLED=true each
question is also traced and scored in Langfuse.
"""
import copy
import json
import sys
import tempfile
import time
from pathlib import Path

import httpx

from config import Config

QUESTIONS_FILE = Path(__file__).parent / "questions.json"
RESULTS_FILE = Path(__file__).parent / "results.md"

METRICS = ("keyword_recall", "source_ok", "seconds")

REFUSAL_PHRASES = (
    "not found", "could not find", "couldn't find", "cannot find", "can't find",
    "no information", "not mentioned", "don't know", "do not know",
    "does not contain", "does not mention", "does not specify", "do not contain",
)

# Success criteria, fixed before the runs
TARGETS = {"keyword_recall": 0.7, "source_ok": 0.8}


def score(item: dict, result: dict) -> dict:
    answer = result.get("answer", "").lower().replace("\u2019", "'")
    keywords = item.get("expected_keywords", [])

    if item.get("expect_refusal"):
        recall = float(any(phrase in answer for phrase in REFUSAL_PHRASES))
    elif keywords:
        recall = sum(k.lower() in answer for k in keywords) / len(keywords)
    else:
        recall = 1.0

    source_ok = None
    if item.get("expected_source"):
        source_ok = float(any(
            s.get("source_type") == "document"
            and s.get("source") == item["expected_source"]
            and item.get("expected_page") in (None, s.get("page"))
            for s in result.get("sources", [])
        ))

    return {"keyword_recall": recall, "source_ok": source_ok}


def ask_rag(config: Config, question: str, conversation_id: str) -> dict:
    payload = {"question": question, "conversation_id": conversation_id, "documents_only": True}
    response = httpx.post(config.EVAL_API_URL, json=payload, timeout=120)
    response.raise_for_status()
    return response.json()


def ask_baseline(config: Config):
    from services.assistant_service import AssistantService
    from services.llm_service import LLMService

    model = LLMService(config).model

    def ask(question, _):
        answer = AssistantService._get_answer_text(model.invoke(question).content)
        return {"answer": answer, "sources": []}

    return ask


def ask_config(config: Config, chunk_size: int, top_k: int, directory: str, stores: dict):
    """Builds an in-process assistant with these settings.

    The index depends only on chunk_size, so `stores` reuses it across top_k values.
    """

    from ingestion.document_loader import supported_files
    from ingestion.pipeline import ingest_document
    from rag.vector_store import VectorStoreService
    from services.assistant_service import AssistantService
    from services.llm_service import LLMService
    from tools.document_search import create_document_search_tool

    if chunk_size not in stores:
        files = supported_files(config.DOCUMENTS_DIRECTORY)
        if not files:
            raise SystemExit(f"No documents in {config.DOCUMENTS_DIRECTORY}")

        isolated = copy.copy(config)
        # never touch the app's index
        isolated.CHROMA_DIRECTORY = Path(directory) / str(chunk_size)

        store = VectorStoreService(isolated)
        overlap = min(config.CHUNK_OVERLAP, chunk_size // 4)
        for file in files:
            try:
                store.add_documents(ingest_document(str(file), chunk_size, overlap))
            except Exception as e:
                print(f"Skipped {file.name}: {e}")
        stores[chunk_size] = store

    assistant = AssistantService(
        LLMService(config),
        [create_document_search_tool(stores[chunk_size], top_k=top_k)],
        config.SYSTEM_MESSAGE,
    )
    return lambda question, _: assistant.run(question, [], documents_only=True)


def parse_configs(argv: list[str]) -> list[tuple[int, int]]:
    if "--configs" not in argv:
        return []

    try:
        pairs = [
            tuple(int(n) for n in pair.split(":"))
            for pair in argv[argv.index("--configs") + 1].split(",")
        ]
        if all(len(p) == 2 and min(p) > 0 for p in pairs):
            return pairs
    except (IndexError, ValueError):
        pass

    raise SystemExit("--configs expects chunk_size:top_k pairs, e.g. 400:3,800:5")


def evaluate(items: list[dict], ask) -> list[dict]:
    rows = []

    for i, item in enumerate(items):
        started = time.perf_counter()

        # A failed question is a result to analyse, not a reason to lose the whole run
        error = False
        try:
            # fresh conversation per question so history does not leak between cases
            result = ask(item["question"], f"eval-{started}-{i}")
            scores = score(item, result)
        except Exception as e:
            error = True
            result = {"answer": f"ERROR: {e}", "sources": []}
            scores = {"keyword_recall": 0.0, "source_ok": 0.0 if item.get("expected_source") else None}

        rows.append({
            "question": item["question"],
            "error": error,
            "answer": result.get("answer", ""),
            "sources": result.get("sources", []),
            "seconds": time.perf_counter() - started,
            **scores,
        })
        print(f"{scores}  {item['question']}")

    return rows


def summarize(rows: list[dict]) -> dict:
    averages = {}

    for name in METRICS:
        values = [row[name] for row in rows if row[name] is not None]
        averages[name] = round(sum(values) / len(values), 3) if values else None

    return averages


def _cell(value) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.2f}"
    text = " ".join(str(value).split()).replace("|", "\\|")
    return text if len(text) <= 200 else text[:197] + "..."


def _sources(sources: list[dict]) -> str:
    return ", ".join(
        s.get("url") or f"{s.get('source')} p.{s.get('page')}" for s in sources
    ) or "-"


def report(runs: dict[str, list[dict]], model: str) -> str:
    summaries = {name: summarize(rows) for name, rows in runs.items()}
    lines = [
        "# Evaluation results",
        "",
        f"Model: {model}",
        "",
        "| Metric | Target | " + " | ".join(runs) + " |",
        "|---|---|" + "---|" * len(runs),
    ]

    for name in METRICS:
        target = f">= {TARGETS[name]}" if name in TARGETS else "-"
        values = " | ".join(_cell(summary[name]) for summary in summaries.values())
        lines.append(f"| {name} | {target} | {values} |")

    for run_name, rows in runs.items():
        lines += [
            "",
            f"## {run_name}",
            "",
            "| # | Question | Answer | Sources | keyword_recall | source_ok | seconds |",
            "|---|---|---|---|---|---|---|",
        ]
        for number, row in enumerate(rows, start=1):
            cells = [
                number, row["question"], row["answer"], _sources(row["sources"]),
                row["keyword_recall"], row["source_ok"], row["seconds"],
            ]
            lines.append("| " + " | ".join(_cell(c) for c in cells) + " |")

    return "\n".join(lines) + "\n"


def get_langfuse(config: Config):
    if not config.LANGFUSE_ENABLED:
        return None
    from langfuse import Langfuse  # imported lazily: optional when disabled

    return Langfuse(
        host=config.LANGFUSE_HOST,
        public_key=config.LANGFUSE_PUBLIC_KEY,
        secret_key=config.LANGFUSE_SECRET_KEY,
    )


def send_to_langfuse(config: Config, runs: dict[str, list[dict]]) -> None:
    langfuse = get_langfuse(config)
    if not langfuse:
        return

    for run_name, rows in runs.items():
        for row in rows:
            with langfuse.start_as_current_observation(name=f"eval-{run_name}", input=row["question"]) as span:
                span.update(output=row["answer"], metadata={"model": config.MODEL, "seconds": row["seconds"]})
                for name in TARGETS:
                    if row[name] is not None:
                        span.score(name=name, value=row[name])

    langfuse.flush()
    print(f"Traces sent to Langfuse at {config.LANGFUSE_HOST}")


def run(argv: list[str]) -> int:
    config = Config()
    items = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))

    configs = parse_configs(argv)
    runs = {}

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        stores = {}
        for chunk_size, top_k in configs:
            ask = ask_config(config, chunk_size, top_k, directory, stores)
            runs[f"chunk{chunk_size}_k{top_k}"] = evaluate(items, ask)

    if not configs:
        runs["rag"] = evaluate(items, lambda q, cid: ask_rag(config, q, cid))
    if "--baseline" in argv:
        runs["baseline"] = evaluate(items, ask_baseline(config))

    RESULTS_FILE.write_text(report(runs, config.MODEL), encoding="utf-8")

    for name, rows in runs.items():
        print(f"\n{name}: {summarize(rows)}")
    print(f"Report: {RESULTS_FILE}")

    send_to_langfuse(config, runs)

    # CI gate: fail the run when the first RAG run's answers drop below the minimum keyword recall
    first = next(iter(runs.values()))
    if all(row["error"] for row in first):
        return 1
    return 0 if summarize(first)["keyword_recall"] >= config.EVAL_MIN_SCORE else 1


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
