import httpx
import pytest
from langchain_core.documents import Document

from tools import searxng_search, website_reader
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


def test_document_search_with_nothing_found():
    result = run(create_document_search_tool(FakeStore([])), query="oil")

    assert result.artifact["found"] is False and result.artifact["sources"] == []


# IP literals only, so no DNS lookup happens
@pytest.mark.parametrize("url", [
    "file:///etc/passwd",
    "http://localhost/",
    "http://127.0.0.1/",
    "http://10.0.0.5/",
    "http://169.254.169.254/latest/meta-data/",
    "http://[::1]/",
    "http://user:pw@93.184.216.34/",
    "http://93.184.216.34:8080/",
])
def test_website_reader_blocks_unsafe_urls(url):
    with pytest.raises(ValueError):
        website_reader._validate_public_url(url)


def test_website_reader_blocks_redirect_to_private_address(monkeypatch):
    real_client = httpx.Client
    requested = []

    def handler(request):
        requested.append(request.url.host)
        return httpx.Response(302, headers={"location": "http://127.0.0.1/admin"})

    monkeypatch.setattr(
        website_reader.httpx, "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs)
    )
    result = run(website_reader.create_website_reader_tool(), url="http://93.184.216.34/")

    assert result.artifact["success"] is False
    assert requested == ["93.184.216.34"]


def test_web_search_keeps_only_http_results(monkeypatch):
    data = {"results": [{"url": "javascript:alert(1)"}, {"url": "https://docs.example.com/a", "title": "Doc"}]}
    monkeypatch.setattr(
        searxng_search.httpx, "get",
        lambda url, **kwargs: httpx.Response(200, json=data, request=httpx.Request("GET", url))
    )
    result = run(searxng_search.create_searxng_search_tool("http://searx"), query="x")

    assert [s["url"] for s in result.artifact["sources"]] == ["https://docs.example.com/a"]


def test_web_search_service_down(monkeypatch):
    def fail(url, **kwargs):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(searxng_search.httpx, "get", fail)
    result = run(searxng_search.create_searxng_search_tool("http://searx"), query="x")

    assert result.artifact["success"] is False
