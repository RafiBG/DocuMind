"""
Searches uploaded technical documents using the vector store.
"""
from typing import Any
from langchain_core.tools import tool
from rag.vector_store import VectorStoreService


def create_document_search_tool(
    vector_store: VectorStoreService,
    top_k: int = 5
):
    """Creates a document search tool using the provided vector store."""

    @tool(response_format="content_and_artifact")
    def document_search(query: str) -> tuple[str, dict[str, Any]]:
        """Search uploaded technical documents for relevant information.

        Use this tool when the user asks about uploaded manuals,
        technical specifications, procedures, or maintenance information.

        Args:
            query: A clear description of the information to find.
        """

        query = query.strip()

        if not query:
            return (
                "A search query is required.",
                {
                    "success": False,
                    "results": [],
                    "sources": []
                }
            )

        documents = vector_store.search(query, k=top_k)

        results = []
        sources = []

        for document in documents:
            content = document.page_content.strip()

            if not content:
                continue

            source = document.metadata.get("source", "Unknown")
            page = document.metadata.get("page", "Unknown")

            results.append({
                "content": content,
                "source": source,
                "page": page
            })

            sources.append({
                "source_type": "document",
                "source": source,
                "page": page,
                "excerpt": content
            })

        # Prepare the information that the LLM will receive.
        if results:
            content = "\n\n".join(
                (
                    f"Source: {item['source']}\n"
                    f"Page: {item['page']}\n"
                    f"Content: {item['content']}"
                )
                for item in results
            )
        else:
            content = "No relevant information was found in the uploaded documents."

        artifact = {
            "success": True,
            "query": query,
            "found": bool(results),
            "results": results,
            "sources": sources
        }

        return content, artifact

    return document_search
