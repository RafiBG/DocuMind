from config import Config
from tools.searxng_search import create_searxng_search_tool


config = Config()

web_search = create_searxng_search_tool(
    host = config.SEARXNG_HOST,
    search_limit = config.SEARXNG_SEARCH_LIMIT,
    allowed_engines = config.SEARXNG_ALLOWED_ENGINES
)

result = web_search.invoke({
    "type": "tool_call",
    "name": web_search.name,
    "args": {
        "query": "Python programming language official documentation"
    },
    "id": "test-call-1"
})

print("\nCONTENT:")
print(result.content)

print("\nARTIFACT:")
print(result.artifact)
