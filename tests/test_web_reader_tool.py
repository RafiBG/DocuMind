from config import Config
from tools.website_reader import create_website_reader_tool


config = Config()

website_reader = create_website_reader_tool(
    timeout = config.WEBSITE_READER_TIMEOUT,
    max_characters = config.WEBSITE_READER_MAX_CHARACTERS,
    max_bytes = config.WEBSITE_READER_MAX_BYTES,
    max_redirects = config.WEBSITE_READER_MAX_REDIRECTS
)

result = website_reader.invoke({
    "type": "tool_call",
    "name": website_reader.name,
    "args": {
        "url": "https://docs.python.org/3/tutorial/index.html"
    },
    "id": "test-call-1"
})

print("\nCONTENT:")
print(result.content)

print("\nARTIFACT:")
print(result.artifact)
