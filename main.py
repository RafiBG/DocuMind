import uvicorn
import webbrowser
import sys
from threading import Timer
from web.app import app
from config import Config
from services.llm_service import LLMService
from services.conversation_memory import ConversationMemoryService
from services.assistant_service import AssistantService
from rag.vector_store import VectorStoreService

from tools.document_search import create_document_search_tool
from tools.searxng_search import create_searxng_search_tool
from tools.website_reader import create_website_reader_tool
from tools.datetime_tool import current_datetime

def open_browser(config: Config):
    try:
        print("Opening dashboard...")
        webbrowser.open(
            f"http://{config.APP_HOST}:{config.APP_PORT}"
        )
    except Exception as e:
        print(f"Browser error: {e}")


# Initializes application services, tools and starts the server
def main():
    try:
        config = Config()

        # Initialize core services
        llm_service = LLMService(config)
        vector_store = VectorStoreService(config)
        conversation_memory = ConversationMemoryService(max_turns = 5)

        # LangChain tools
        document_search = create_document_search_tool(
            vector_store = vector_store,
            top_k = config.RETRIEVER_TOP_K
        )

        searxng_search = create_searxng_search_tool(
            host = config.SEARXNG_HOST,
            search_limit = config.SEARXNG_SEARCH_LIMIT,
            allowed_engines = config.SEARXNG_ALLOWED_ENGINES
        )

        website_reader = create_website_reader_tool(
            timeout = config.WEBSITE_READER_TIMEOUT,
            max_characters = config.WEBSITE_READER_MAX_CHARACTERS,
            max_bytes = config.WEBSITE_READER_MAX_BYTES,
            max_redirects = config.WEBSITE_READER_MAX_REDIRECTS
        )

        # Register available tools
        tools = [
            document_search,
            searxng_search,
            website_reader,
            current_datetime
        ]

        # Initialize the AI assistant
        assistant_service = AssistantService(
            llm_service = llm_service,
            tools = tools,
            system_message = config.SYSTEM_MESSAGE
        )

        # Services available to FastAPI
        app.state.config = config
        app.state.llm_service = llm_service
        app.state.vector_store = vector_store
        app.state.conversation_memory = conversation_memory
        app.state.tools = tools
        app.state.assistant_service = assistant_service

        # Open the dashboard
        browser_timer = Timer(
            1.5,
            open_browser,
            args = [config]
        )
        browser_timer.daemon = True
        browser_timer.start()

        print("\n--- Starting DocuMind ---")

        print("Chat provider:", config.PROVIDER)
        print("Chat model:", config.MODEL)

        print("Embedding provider:", config.EMBEDDING_PROVIDER)
        print("Embedding model:", config.EMBEDDING_MODEL)
        print("Embedding URL:", config.EMBEDDING_BASE_URL)

        print("Conversation memory: Enabled")
        print("Memory turns: 5")

        print("Available tools:")
        for tool in tools:
            print(f"- {tool.name}")

        # Configure and start the FastAPI server
        server_config = uvicorn.Config(
            app,
            host = config.APP_HOST,
            port = config.APP_PORT,
            log_level = config.LOG_LEVEL.lower()
        )

        server = uvicorn.Server(server_config)
        server.run()

    except KeyboardInterrupt:
        print("\nStopping DocuMind...")

    except Exception as e:
        print(f"Critical Startup Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
