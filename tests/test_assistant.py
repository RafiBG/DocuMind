import asyncio

from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.tools import tool

from services.assistant_service import AssistantService


@tool(response_format="content_and_artifact")
def lookup(query: str):
    """Fake document search."""
    source = {"source_type": "document", "source": "manual.pdf", "page": 3}
    return "found", {"sources": [source, source]}


def call(name, call_id="1"):
    return [{"name": name, "args": {"query": "q"}, "id": call_id, "type": "tool_call"}]


class FakeModel:
    """Returns the scripted replies in order; records what it was sent."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.seen = []

    def invoke(self, messages):
        self.seen.append(list(messages))
        return self.replies.pop(0)

    async def astream(self, messages):
        yield self.invoke(messages)


class FakeLLM:
    def __init__(self, bound, unbound=None):
        self.bound = bound
        self.model = unbound

    def bind_tools(self, tools):
        return self.bound


def make(bound, unbound=None, **kwargs):
    return AssistantService(FakeLLM(bound, unbound), [lookup], "system", **kwargs)


def test_tool_call_then_answer_with_unique_sources():
    model = FakeModel([AIMessage(content="", tool_calls=call("lookup")), AIMessage(content="Answer")])
    result = make(model).run("question", [])

    assert result["answer"] == "Answer"
    assert result["tools_used"] == ["lookup"]
    assert result["sources"] == [{"source_type": "document", "source": "manual.pdf", "page": 3}]


def test_history_is_sent_between_system_and_question():
    model = FakeModel([AIMessage(content="ok")])
    history = [{"role": "user", "content": "before"}, {"role": "assistant", "content": "reply"}]
    make(model).run("now", history)

    assert [m.content for m in model.seen[0]] == ["system", "before", "reply", "now"]


def test_unknown_tool_does_not_crash():
    model = FakeModel([AIMessage(content="", tool_calls=call("nope")), AIMessage(content="ok")])
    result = make(model).run("question", [])

    assert result["answer"] == "ok"
    assert "not available" in model.seen[1][-1].content


def test_iteration_limit_falls_back_to_model_without_tools():
    looping = FakeModel([AIMessage(content="", tool_calls=call("lookup"))] * 2)
    plain = FakeModel([AIMessage(content="final")])
    result = make(looping, plain, max_tool_iterations=2).run("question", [])

    assert result["answer"] == "final"
    assert result["tools_used"] == ["lookup", "lookup"]


def test_stream_emits_status_tokens_and_done():
    model = FakeModel([
        AIMessageChunk(content="", tool_call_chunks=[{"name": "lookup", "args": '{"query": "q"}', "id": "1", "index": 0}]),
        AIMessageChunk(content="Answer"),
    ])

    async def collect():
        return [event async for event in make(model).run_stream("question", [])]

    events = asyncio.run(collect())

    assert [e["type"] for e in events] == ["status", "token", "done"]
    assert events[-1]["answer"] == "Answer"
    assert len(events[-1]["sources"]) == 1


def test_documents_only_never_runs_other_tools():
    @tool
    def searxng_search(query: str):
        """Fake web search."""
        raise AssertionError("web search must not run")

    model = FakeModel([AIMessage(content="", tool_calls=call("searxng_search")), AIMessage(content="ok")])
    service = AssistantService(FakeLLM(model), [searxng_search], "system")
    result = service.run("question", [], documents_only=True)

    assert result["answer"] == "ok"
    assert "not available" in model.seen[1][-1].content
    assert "only from the uploaded documents" in model.seen[0][0].content


def test_chunks_of_one_page_are_merged():
    page = {"source_type": "document", "source": "m.pdf", "page": 1}
    merged = AssistantService._unique_sources([{**page, "excerpt": "one"}, {**page, "excerpt": "two"}])

    assert len(merged) == 1 and merged[0]["excerpt"] == "one\n...\ntwo"


def test_documents_only_searches_even_if_the_model_does_not_ask():
    @tool(response_format="content_and_artifact")
    def document_search(query: str):
        """Fake document search."""
        return f"text about {query}", {"sources": [{"source": "m.pdf", "page": 1}]}

    model = FakeModel([AIMessage(content="ok")])
    service = AssistantService(FakeLLM(model), [document_search], "general")
    result = service.run("oil", [], documents_only=True)

    assert result["sources"] == [{"source": "m.pdf", "page": 1}]
    assert model.seen[0][-1].content == "text about oil"
    assert "general" not in model.seen[0][0].content


def test_documents_only_stream_searches_first():
    @tool(response_format="content_and_artifact")
    def document_search(query: str):
        """Fake document search."""
        return "text", {"sources": [{"source": "m.pdf", "page": 1}]}

    service = AssistantService(FakeLLM(FakeModel([AIMessageChunk(content="ok")])), [document_search], "general")

    async def collect():
        return [event async for event in service.run_stream("q", [], documents_only=True)]

    events = asyncio.run(collect())

    assert [e["type"] for e in events] == ["status", "token", "done"]
    assert events[-1]["sources"] == [{"source": "m.pdf", "page": 1}]
