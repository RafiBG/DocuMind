import os
from pathlib import Path
from dotenv import load_dotenv


class Config:
    def __init__(self) -> None:
        load_dotenv(override=True)

        # APPLICATION
        self.APP_NAME = os.getenv("APP_NAME", "DocuMind")
        self.APP_HOST = os.getenv("APP_HOST", "127.0.0.1")
        self.APP_PORT = int(os.getenv("APP_PORT", "8000"))

        # PROVIDER ENDPOINTS
        self.OLLAMA_HOST = os.getenv(
            "OLLAMA_HOST",
            "http://localhost:11434"
        ).rstrip("/")

        self.LM_STUDIO_HOST = os.getenv(
            "LM_STUDIO_HOST",
            "http://127.0.0.1:1234/v1"
        ).rstrip("/")

        self.OPENAI_HOST = os.getenv(
            "OPENAI_HOST",
            "https://api.openai.com/v1"
        ).rstrip("/")

        # CHAT MODEL
        self.PROVIDER = os.getenv(
            "PROVIDER",
            "ollama"
        ).strip().lower()

        chat_urls = {
            "ollama": f"{self.OLLAMA_HOST}/v1",
            "lmstudio": self.LM_STUDIO_HOST,
            "cloud": self.OPENAI_HOST
        }

        chat_keys = {
            "ollama": "ollama",
            "lmstudio": "lm-studio",
            "cloud": ""
        }

        chat_models = {
            "ollama": "qwen3:1.7b",
            "lmstudio": "your-loaded-model",
            "cloud": "gpt-4.1-mini"
        }

        if self.PROVIDER not in chat_urls:
            raise ValueError(
                "Invalid PROVIDER. Choose ollama, lmstudio or cloud."
            )

        self.LLM_BASE_URL = chat_urls[self.PROVIDER]

        api_key = os.getenv("API_KEY", "").strip()

        self.API_KEY = api_key or chat_keys[self.PROVIDER]

        self.MODEL = os.getenv(
            "MODEL",
            chat_models[self.PROVIDER]
        )

        self.TEMPERATURE = float(os.getenv("TEMPERATURE", "0.7"))
        self.MAX_TOKENS = int(os.getenv("MAX_TOKENS", "8096"))

        # SYSTEM MESSAGE
        self.SYSTEM_MESSAGE = os.getenv(
            "SYSTEM_MESSAGE",
            "You are DocuMind, a helpful AI assistant for technical "
            "documentation and general questions. "
            "Respond naturally to normal conversation without using tools "
            "unnecessarily. "
            "When the user asks about uploaded documents, use the "
            "available document search tool to retrieve relevant information. "
            "Never invent information from documents. "
            "If a tool cannot find the requested information, clearly "
            "explain that it was not found."
        ).replace("\\n", "\n")

        # EMBEDDING MODEL
        self.EMBEDDING_PROVIDER = os.getenv(
            "EMBEDDING_PROVIDER",
            self.PROVIDER
        ).strip().lower()

        embedding_urls = {
            "ollama": self.OLLAMA_HOST,
            "lmstudio": self.LM_STUDIO_HOST,
            "cloud": self.OPENAI_HOST
        }

        embedding_keys = {
            "ollama": "ollama",
            "lmstudio": "lm-studio",
            "cloud": ""
        }

        if self.EMBEDDING_PROVIDER not in embedding_urls:
            raise ValueError(
                "Invalid EMBEDDING_PROVIDER. "
                "Choose ollama, lmstudio or cloud."
            )

        self.EMBEDDING_BASE_URL = embedding_urls[
            self.EMBEDDING_PROVIDER
        ]

        embedding_api_key = os.getenv(
            "EMBEDDING_API_KEY",
            ""
        ).strip()

        self.EMBEDDING_API_KEY = (
            embedding_api_key
            or chat_keys[self.PROVIDER]
            if False else
            embedding_api_key
        )

        if not self.EMBEDDING_API_KEY:
            self.EMBEDDING_API_KEY = (
                api_key
                or embedding_keys[self.EMBEDDING_PROVIDER]
            )

        self.EMBEDDING_MODEL = os.getenv(
            "EMBEDDING_MODEL",
            "embeddinggemma:300m"
        )

        # RAG SETTINGS
        self.CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "800"))
        self.CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "120"))
        self.RETRIEVER_TOP_K = int(os.getenv("RETRIEVER_TOP_K", "5"))

        # DOCUMENT STORAGE
        self.DOCUMENTS_DIRECTORY = Path(
            os.getenv("DOCUMENTS_DIRECTORY", "./data/documents")
        )

        self.CHROMA_DIRECTORY = Path(
            os.getenv("CHROMA_DIRECTORY", "./data/chroma")
        )

        # WEB SEARCH SETTINGS
        self.SEARXNG_HOST = os.getenv(
            "SEARXNG_HOST",
            "http://127.0.0.1:8080"
        ).rstrip("/")

        self.SEARXNG_SEARCH_LIMIT = int(
            os.getenv("SEARXNG_SEARCH_LIMIT", "5")
        )

        self.SEARXNG_ALLOWED_ENGINES = os.getenv(
            "SEARXNG_ALLOWED_ENGINES",
            ""
        )

        # WEBSITE READER SETTINGS (Scraping)
        self.WEBSITE_READER_TIMEOUT = int(
            os.getenv("WEBSITE_READER_TIMEOUT", "20")
        )

        self.WEBSITE_READER_MAX_CHARACTERS = int(
            os.getenv("WEBSITE_READER_MAX_CHARACTERS", "8000")
        )

        self.WEBSITE_READER_MAX_BYTES = int(
            os.getenv("WEBSITE_READER_MAX_BYTES", "2000000")
        )

        self.WEBSITE_READER_MAX_REDIRECTS = int(
            os.getenv("WEBSITE_READER_MAX_REDIRECTS", "5")
        )

        # Create required directories if they don't exist
        self.DOCUMENTS_DIRECTORY.mkdir(parents=True, exist_ok=True)
        self.CHROMA_DIRECTORY.mkdir(parents=True, exist_ok=True)

        # LANGFUSE (evaluation tracing; disabled unless LANGFUSE_ENABLED=true)
        self.LANGFUSE_ENABLED = os.getenv("LANGFUSE_ENABLED", "false").lower() == "true"
        self.LANGFUSE_HOST = os.getenv("LANGFUSE_HOST", "http://localhost:3000")
        self.LANGFUSE_PUBLIC_KEY = os.getenv("LANGFUSE_PUBLIC_KEY", "")
        self.LANGFUSE_SECRET_KEY = os.getenv("LANGFUSE_SECRET_KEY", "")

        # EVALUATION
        self.EVAL_API_URL = os.getenv("EVAL_API_URL", "http://127.0.0.1:8000/api/chat/")

        self.EVAL_MIN_SCORE = float(os.getenv("EVAL_MIN_SCORE", "0"))

        # LOGGING
        self.LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")