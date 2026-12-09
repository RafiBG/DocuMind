from langchain_core.documents import Document

from services.assistant_service import AssistantService
from tools.document_search import create_document_search_tool


def run(tool, **args):
    return tool.invoke({"type": "tool_call", "name": tool.name, "args": args, "id": "1"})


class FakeStore:
    def __init__(self, documents):
        self.documents = documents

    def search(self, query, k):
        return self.documents[:k]


def test_document_search_returns_sources():
    store = FakeStore([Document(page_content="Change the oil.", metadata={"source": "m.pdf", "page": 7})])
    result = run(create_document_search_tool(store), query="oil")

    assert "m.pdf" in result.content and "Page: 7" in result.content
    assert result.artifact["sources"] == [
        {"source_type": "document", "source": "m.pdf", "page": 7, "excerpt": "Change the oil."}
    ]


def test_chunks_of_one_page_are_merged():
    page = {"source_type": "document", "source": "m.pdf", "page": 1}
    merged = AssistantService._unique_sources([{**page, "excerpt": "one"}, {**page, "excerpt": "two"}])

    assert len(merged) == 1 and merged[0]["excerpt"] == "one\n...\ntwo"
