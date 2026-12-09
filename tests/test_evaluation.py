from types import SimpleNamespace

import pytest

from evaluation import evaluate as ev


def source(name="m.pdf", page=2, kind="document"):
    return {"source_type": kind, "source": name, "page": page}


def test_keyword_recall():
    item = {"expected_keywords": ["Paris", "France"]}
    assert ev.score(item, {"answer": "Paris"})["keyword_recall"] == 0.5


def test_refusal_needs_any_phrase():
    item = {"expect_refusal": True}
    assert ev.score(item, {"answer": "There is no information."})["keyword_recall"] == 1.0
    assert ev.score(item, {"answer": "It is 42."})["keyword_recall"] == 0.0


def test_source_ok_requires_the_expected_document_and_page():
    item = {"expected_source": "m.pdf", "expected_page": 2}

    def ok(*sources):
        return ev.score(item, {"answer": "", "sources": list(sources)})["source_ok"]

    assert ok(source()) == 1.0
    assert ok(source(page=3)) == 0.0
    assert ok(source(name="other.pdf")) == 0.0
    assert ok(source(kind="web")) == 0.0
    assert ev.score({}, {"answer": ""})["source_ok"] is None


def test_run_with_baseline_writes_report_and_survives_errors(tmp_path, monkeypatch):
    def rag(config, question, conversation_id):
        if "boom" in question:
            raise RuntimeError("timeout")
        return {"answer": "a | b", "sources": [source()]}

    questions = tmp_path / "q.json"
    questions.write_text(
        '[{"question": "ok", "expected_keywords": ["a"], "expected_source": "m.pdf"},'
        ' {"question": "boom", "expected_keywords": ["a"]}]'
    )
    monkeypatch.setattr(ev, "QUESTIONS_FILE", questions)
    monkeypatch.setattr(ev, "RESULTS_FILE", tmp_path / "results.md")
    monkeypatch.setattr(ev, "ask_rag", rag)
    monkeypatch.setattr(ev, "ask_baseline", lambda config: lambda q, cid: {"answer": "x", "sources": []})
    # Config reads .env with override=True, so patch the object, not the environment
    config = SimpleNamespace(MODEL="fake", EVAL_MIN_SCORE=0, LANGFUSE_ENABLED=False)
    monkeypatch.setattr(ev, "Config", lambda: config)

    assert ev.run(["--baseline"]) == 0

    text = (tmp_path / "results.md").read_text()
    assert "| keyword_recall | >= 0.7 | 0.50 | 0.00 |" in text
    assert "ERROR: timeout" in text and "a \\| b" in text


def test_configs_are_compared_without_a_server(tmp_path, monkeypatch):
    config = SimpleNamespace(MODEL="fake", EVAL_MIN_SCORE=0, LANGFUSE_ENABLED=False)
    monkeypatch.setattr(ev, "Config", lambda: config)
    monkeypatch.setattr(ev, "RESULTS_FILE", tmp_path / "results.md")
    monkeypatch.setattr(ev, "ask_config", lambda *args: lambda q, cid: {"answer": "", "sources": []})
    monkeypatch.setattr(ev, "ask_rag", lambda *args: pytest.fail("API must not be called"))

    assert ev.run(["--configs", "400:3,800:5"]) == 0
    assert "| chunk400_k3 | chunk800_k5 |" in (tmp_path / "results.md").read_text()


@pytest.mark.parametrize("argv", [["--configs"], ["--configs", "400"], ["--configs", "0:3"]])
def test_bad_configs_are_rejected(argv):
    with pytest.raises(SystemExit):
        ev.parse_configs(argv)


@pytest.mark.parametrize("answer, refused", [
    ("It does not cover water damage.", 0.0),
    ("I couldn\u2019t find it.", 1.0),
    ("The document does not mention a warranty.", 1.0),
])
def test_refusal_phrases(answer, refused):
    assert ev.score({"expect_refusal": True}, {"answer": answer})["keyword_recall"] == refused


def test_run_fails_when_every_question_errors(tmp_path, monkeypatch):
    def down(*args):
        raise RuntimeError("server down")

    config = SimpleNamespace(MODEL="fake", EVAL_MIN_SCORE=0, LANGFUSE_ENABLED=False)
    monkeypatch.setattr(ev, "Config", lambda: config)
    monkeypatch.setattr(ev, "RESULTS_FILE", tmp_path / "results.md")
    monkeypatch.setattr(ev, "ask_rag", down)

    assert ev.run([]) == 1
