import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.tools import tool

from api import chat
from services.assistant_service import AssistantService
from services.conversation_memory import ConversationMemoryService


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


def test_chat_passes_documents_only():
    seen = {}

    class Assistant:
        def run(self, question, history, documents_only=False):
            seen["documents_only"] = documents_only
            return {"answer": "ok", "sources": [], "tools_used": []}

    app = FastAPI()
    app.include_router(chat.router, prefix="/api/chat")
    app.state.conversation_memory = ConversationMemoryService()
    app.state.assistant_service = Assistant()
    TestClient(app).post("/api/chat/", json={"question": "q", "conversation_id": "c", "documents_only": True})

    assert seen["documents_only"] is True
