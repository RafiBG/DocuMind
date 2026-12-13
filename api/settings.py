from pathlib import Path
from fastapi import APIRouter, HTTPException
from config import Config

router = APIRouter()

# The .env file lives in the project root (parent of the api/ package)
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"

# Settings editable from the settings page, grouped for the UI
EDITABLE_SETTINGS = {
    "Authentication & API Keys": ["API_KEY", "EMBEDDING_API_KEY"],
    "Model & Provider": ["PROVIDER", "MODEL", "TEMPERATURE", "MAX_TOKENS",
                         "OLLAMA_HOST", "LM_STUDIO_HOST", "OPENAI_HOST"],
    "Behavior": ["SYSTEM_MESSAGE", "LOG_LEVEL"],
    "Embeddings & RAG": ["EMBEDDING_PROVIDER", "EMBEDDING_MODEL",
                         "CHUNK_SIZE", "CHUNK_OVERLAP", "RETRIEVER_TOP_K"],
    "Web Search": ["SEARXNG_HOST", "SEARXNG_SEARCH_LIMIT", "SEARXNG_ALLOWED_ENGINES"],
}

ALL_EDITABLE = {key for keys in EDITABLE_SETTINGS.values() for key in keys}

# Rendered as type="password" with a Show/Hide button
SECRET_KEYS = {"API_KEY", "EMBEDDING_API_KEY"}

HELP_TEXT = {
    "API_KEY": "API key for your chat provider (leave empty for Ollama / LM Studio).",
    "EMBEDDING_API_KEY": "Optional separate API key for embeddings.",
    "PROVIDER": "Platform hosting your chat model: ollama, lmstudio or cloud.",
    "MODEL": "Exact model string, e.g. 'qwen3:1.7b' or 'gpt-4.1-mini'.",
    "TEMPERATURE": "Randomness: 0.0 is deterministic, 1.0 is creative.",
    "MAX_TOKENS": "Maximum tokens sent to the AI.",
    "OLLAMA_HOST": "Standard: http://localhost:11434",
    "LM_STUDIO_HOST": "Standard: http://127.0.0.1:1234/v1",
    "OPENAI_HOST": "The API endpoint for your cloud provider.",
    "SYSTEM_MESSAGE": "Base instructions that define the assistant's persona. "
                      "Line breaks are saved as \\n in the .env file.",
    "LOG_LEVEL": "Server log verbosity.",
    "EMBEDDING_PROVIDER": "Platform hosting the embedding model.",
    "EMBEDDING_MODEL": "Model used for RAG document search.",
    "CHUNK_SIZE": "Characters per document chunk.",
    "CHUNK_OVERLAP": "Overlapping characters between chunks.",
    "RETRIEVER_TOP_K": "How many chunks to retrieve per query.",
    "SEARXNG_HOST": "Your SearXNG address, e.g. http://127.0.0.1:8080",
    "SEARXNG_SEARCH_LIMIT": "How many web results the AI looks at.",
    "SEARXNG_ALLOWED_ENGINES": "Comma-separated engines (google, brave, duckduckgo...). Empty = all.",
}


def _read_env() -> dict[str, str]:
    """Read the .env file into a dict (comments and blank lines skipped)."""
    if not ENV_FILE.exists():
        return {}

    values = {}
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip()

    return values


def _write_env(updates: dict[str, str]) -> None:
    """Update existing keys in .env and append any that are missing."""
    lines = []
    remaining = dict(updates)

    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and "=" in stripped:
                key = stripped.split("=", 1)[0].strip()
                if key in remaining:
                    lines.append(f"{key}={remaining.pop(key)}")
                    continue
            lines.append(line)

    for key, value in remaining.items():
        lines.append(f"{key}={value}")

    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


@router.get("/")
async def get_settings():
    """Return the current editable settings, grouped for the settings page."""
    current = _read_env()
    config = Config()

    defaults = {
        "PROVIDER": config.PROVIDER,
        "MODEL": config.MODEL,
        "TEMPERATURE": str(config.TEMPERATURE),
        "MAX_TOKENS": str(config.MAX_TOKENS),
        "OLLAMA_HOST": config.OLLAMA_HOST,
        "LM_STUDIO_HOST": config.LM_STUDIO_HOST,
        "OPENAI_HOST": config.OPENAI_HOST,
        "SYSTEM_MESSAGE": config.SYSTEM_MESSAGE,
        "EMBEDDING_PROVIDER": config.EMBEDDING_PROVIDER,
        "EMBEDDING_MODEL": config.EMBEDDING_MODEL,
        "CHUNK_SIZE": str(config.CHUNK_SIZE),
        "CHUNK_OVERLAP": str(config.CHUNK_OVERLAP),
        "RETRIEVER_TOP_K": str(config.RETRIEVER_TOP_K),
        "SEARXNG_HOST": config.SEARXNG_HOST,
        "SEARXNG_SEARCH_LIMIT": str(config.SEARXNG_SEARCH_LIMIT),
        "SEARXNG_ALLOWED_ENGINES": config.SEARXNG_ALLOWED_ENGINES,
        "LOG_LEVEL": config.LOG_LEVEL,
    }

    groups = []
    for group, keys in EDITABLE_SETTINGS.items():
        settings = []
        for key in keys:
            value = current.get(key, defaults.get(key, ""))

            # Show real line breaks in the textarea instead of literal \n
            if key == "SYSTEM_MESSAGE":
                value = value.replace("\\n", "\n")

            settings.append({
                "key": key,
                "value": value,
                "secret": key in SECRET_KEYS,
                "type": "textarea" if key == "SYSTEM_MESSAGE" else "text",
                "help": HELP_TEXT.get(key, ""),
            })

        groups.append({"name": group, "settings": settings})

    return {
        "application": config.APP_NAME,
        "restart_required": True,
        "groups": groups,
    }


@router.put("/")
async def update_settings(updates: dict[str, str]):
    """Save settings to the .env file. Takes effect after a server restart."""
    unknown = set(updates) - ALL_EDITABLE
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown settings: {', '.join(sorted(unknown))}"
        )
    if not updates:
        raise HTTPException(status_code=400, detail="No settings provided.")

    # Keep .env one-line-per-setting: real newlines become literal \n
    if "SYSTEM_MESSAGE" in updates:
        updates["SYSTEM_MESSAGE"] = (
            updates["SYSTEM_MESSAGE"]
            .replace("\r\n", "\n")
            .replace("\n", "\\n")
        )

    _write_env(updates)
    return {"saved": sorted(updates), "restart_required": True}