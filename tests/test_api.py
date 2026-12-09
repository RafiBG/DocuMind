from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api import chat, documents
from services.conversation_memory import ConversationMemoryService


class FakeStore:
    def __init__(self):
        self.added = []

    def add_documents(self, chunks):
        self.added.extend(chunks)
        return len(chunks)


class FakeAssistant:
    def __init__(self, error=False):
        self.error = error

    def run(self, question, history, documents_only=False):
        if self.error:
            raise RuntimeError("secret internal detail")
        self.documents_only = documents_only
        return {"answer": f"{len(history)} old", "sources": [], "tools_used": []}


@pytest.fixture
def app(tmp_path):
    app = FastAPI()
    app.include_router(chat.router, prefix="/api/chat")
    app.include_router(documents.router, prefix="/api/documents")
    app.state.config = SimpleNamespace(DOCUMENTS_DIRECTORY=tmp_path / "docs", CHUNK_SIZE=200, CHUNK_OVERLAP=20)
    app.state.vector_store = FakeStore()
    app.state.conversation_memory = ConversationMemoryService(max_turns=2)
    app.state.assistant_service = FakeAssistant()
    return app


@pytest.fixture
def client(app):
    return TestClient(app)


def upload(client, name, content=b"Some technical text."):
    return client.post("/api/documents/upload", files={"file": (name, content)})


def test_upload_then_list(client, app):
    assert client.get("/api/documents/").json() == {"documents": []}

    response = upload(client, "manual.md")

    assert response.status_code == 200
    assert response.json()["chunks"] == len(app.state.vector_store.added) == 1
    assert client.get("/api/documents/").json() == {"documents": ["manual.md"]}


@pytest.mark.parametrize("name, content, status", [
    ("virus.exe", b"x", 400),
    ("empty.txt", b"", 400),
    ("big.txt", b"x" * (20 * 1024 * 1024 + 1), 413),
])
def test_upload_rejects_bad_files(client, name, content, status):
    assert upload(client, name, content).status_code == status


def test_upload_cannot_escape_documents_directory(client, tmp_path):
    upload(client, "../escape.txt")

    assert not (tmp_path / "escape.txt").exists()
    assert (tmp_path / "docs" / "escape.txt").exists()


def ask(client, question, conversation="c1"):
    return client.post("/api/chat/", json={"question": question, "conversation_id": conversation})


def test_chat_remembers_only_its_own_conversation(client):
    assert ask(client, "first").json()["answer"] == "0 old"
    assert ask(client, "second").json()["answer"] == "2 old"
    assert ask(client, "other", "c2").json()["answer"] == "0 old"


def test_chat_rejects_blank_question(client):
    assert ask(client, "   ").status_code == 400


def test_chat_error_does_not_leak_details(client, app):
    app.state.assistant_service = FakeAssistant(error=True)
    response = ask(client, "q")

    assert response.status_code == 500
    assert "secret" not in response.text


def test_memory_keeps_only_last_turns():
    memory = ConversationMemoryService(max_turns=1)
    memory.add_exchange("c", "q1", "a1")
    memory.add_exchange("c", "q2", "a2")

    assert [m["content"] for m in memory.get_history("c")] == ["q2", "a2"]


def test_chat_passes_documents_only(client, app):
    client.post("/api/chat/", json={"question": "q", "conversation_id": "c", "documents_only": True})

    assert app.state.assistant_service.documents_only is True


def test_failed_upload_leaves_nothing_and_keeps_the_old_copy(client, tmp_path):
    upload(client, "manual.md", b"good")

    assert upload(client, "manual.md", b"   ").status_code == 500
    assert upload(client, "scan.md", b"   ").status_code == 500

    assert client.get("/api/documents/").json() == {"documents": ["manual.md"]}
    assert (tmp_path / "docs" / "manual.md").read_bytes() == b"good"
