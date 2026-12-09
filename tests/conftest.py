# Manual smoke scripts: they call Ollama, SearXNG and the internet at import time.
# Run them directly, e.g. python -m tests.test_web_tool
collect_ignore = [
    "test_document_tool.py",
    "test_web_reader_tool.py",
    "test_web_tool.py",
]
