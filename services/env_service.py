import os
from pathlib import Path
from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"

EDITABLE_KEYS = {
    "APP_NAME", "PROVIDER", "OLLAMA_HOST", "LM_STUDIO_HOST", "OPENAI_HOST",
    "API_KEY", "MODEL", "TEMPERATURE", "MAX_TOKENS", "SYSTEM_MESSAGE",
    "EMBEDDING_PROVIDER", "EMBEDDING_MODEL", "EMBEDDING_API_KEY",
    "CHUNK_SIZE", "CHUNK_OVERLAP", "RETRIEVER_TOP_K",
    "SEARXNG_HOST", "SEARXNG_SEARCH_LIMIT", "SEARXNG_ALLOWED_ENGINES",
    "LOG_LEVEL",
}

class EnvService:
    def read(self) -> dict:
        load_dotenv(ENV_PATH, override=True)
        return {k: os.getenv(k, "") for k in EDITABLE_KEYS}

    def write_selected(self, updates: dict) -> None:
        lines = ENV_PATH.read_text(encoding="utf-8").splitlines() if ENV_PATH.exists() else []
        remaining = {k: str(v) for k, v in updates.items() if k in EDITABLE_KEYS}

        for i, line in enumerate(lines):
            key = line.split("=", 1)[0].strip()
            if key in remaining:
                lines[i] = f"{key}={remaining.pop(key)}"

        # Append anything that wasn't already in the file
        for key, value in remaining.items():
            lines.append(f"{key}={value}")

        ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")