from config import Config
from rag.vector_store import VectorStoreService
from tools.document_search import create_document_search_tool


config = Config()

vector_store = VectorStoreService(config)

document_search = create_document_search_tool(
    vector_store=vector_store,
    top_k = 5
)

result = document_search.invoke({
    "type": "tool_call",
    "name": document_search.name,
    "args": {
        "query": "maintenance procedure"
    },
    "id": "test-call-1"
})

print("\nCONTENT:")
print(result.content)

print("\nARTIFACT:")
print(result.artifact)
