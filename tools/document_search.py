from typing import Any
from tools.base_tool import BaseTool
from rag.vector_store import VectorStoreService


class DocumentSearchTool(BaseTool):
    name = "document_search"

    description = (
        "Search uploaded technical documents for information relevant "
        "to the user's question. Use this when the user asks about "
        "uploaded documents, technical specifications, procedures, "
        "maintenance, or other information that may be in the manuals."
    )

    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "A clear search query describing the information to find."
            }
        },
        "required": ["query"],
        "additionalProperties": False
    }

    def __init__(self, vector_store: VectorStoreService, top_k: int = 5):
        self.vector_store = vector_store
        self.top_k = top_k

    def execute(self, arguments: dict[str, Any]) -> dict[str, Any]:
        query = arguments.get("query", "").strip()

        if not query:
            return {
                "success": False,
                "message": "A search query is required.",
                "results": [],
                "sources": []
            }

        documents = self.vector_store.search(
            query,
            k = self.top_k
        )

        results = []
        sources = []

        for document in documents:
            source = document.metadata.get("source", "Unknown")
            page = document.metadata.get("page", "Unknown")

            results.append({
                "content": document.page_content,
                "source": source,
                "page": page
            })

            sources.append({
                "source": source,
                "page": page
            })

        return {
            "success": True,
            "query": query,
            "found": bool(results),
            "results": results,
            "sources": sources
        }
