
"""
Searches the web through a local SearXNG instance.
"""
import logging
from typing import Any
from urllib.parse import urlsplit
import httpx
from langchain_core.tools import tool


logger = logging.getLogger(__name__)


def create_searxng_search_tool(
    host: str,
    search_limit: int = 5,
    allowed_engines: str = ""
):
    """Creates a web search tool using a local SearXNG instance."""

    host = host.rstrip("/")
    search_limit = max(1, min(search_limit, 10))

    engines = [
        engine.strip()
        for engine in allowed_engines.split(",")
        if engine.strip()
    ]

    @tool(response_format="content_and_artifact")
    def searxng_search(query: str) -> tuple[str, dict[str, Any]]:
        """Search the web for current and external information.

        Use this when the user asks for recent information, external
        sources, or information not available in uploaded documents.

        Args:
            query: A clear search query describing the information needed.
        """

        query = query.strip()

        if not query:
            return (
                "A valid search query is required.",
                {"success": False, "results": [], "sources": []}
            )

        if len(query) > 1000:
            return (
                "The search query is too long.",
                {"success": False, "results": [], "sources": []}
            )

        params = {
            "q": query,
            "format": "json"
        }

        if engines:
            params["engines"] = ",".join(engines)

        try:
            response = httpx.get(
                f"{host}/search",
                params = params,
                timeout = 15.0
            )
            response.raise_for_status()
            data = response.json()

        except httpx.TimeoutException:
            logger.warning("SearXNG search timed out.")
            return (
                "The web search request timed out.",
                {"success": False, "results": [], "sources": []}
            )

        except httpx.HTTPStatusError as exc:
            logger.error(
                "SearXNG returned HTTP status %s.",
                exc.response.status_code
            )
            return (
                "The web search service returned an HTTP error.",
                {"success": False, "results": [], "sources": []}
            )

        except (httpx.RequestError, ValueError):
            logger.exception("Could not retrieve SearXNG search results.")
            return (
                "Could not connect to the web search service.",
                {"success": False, "results": [], "sources": []}
            )

        results = []
        sources = []

        for item in data.get("results", []):
            if not isinstance(item, dict):
                continue

            url = item.get("url")

            if not isinstance(url, str):
                continue

            url = url.strip()

            if not url:
                continue

            parsed_url = urlsplit(url)

            if parsed_url.scheme not in ("http", "https") or not parsed_url.hostname:
                continue

            title = item.get("title") or "Untitled result"
            domain = parsed_url.hostname

            results.append({
                "title": title,
                "url": url,
                "content": item.get("content") or "",
                "domain": domain
            })

            sources.append({
                "source_type": "web",
                "title": title,
                "url": url,
                "domain": domain
            })

            if len(results) >= search_limit:
                break

        # Print results [DEBUG]
        print("\n" + "=" * 60, flush = True)
        print(f"WEB SEARCH: {query}", flush = True)
        print("=" * 60, flush = True)

        for index, result in enumerate(results, start=1):
            print(f"\n[{index}] {result['title']}", flush=True)
            print(f"     Link: {result['url']}", flush=True)

        if not results:
            print("No search results found.", flush=True)

        print("=" * 60 + "\n", flush=True)

        logger.info(
            "SearXNG search completed. Query: %s | Results: %d",
            query,
            len(results)
        )

        # Content goes to the LLM.
        if results:
            content = "\n".join(
                f"{index}. {item['title']}: {item['content']}"
                for index, item in enumerate(results, start=1)
            )
        else:
            content = "No relevant web search results were found."

        # Artifact stays available to the application.
        artifact = {
            "success": True,
            "query": query,
            "found": bool(results),
            "results": results,
            "sources": sources
        }

        return content, artifact

    return searxng_search
