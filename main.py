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
from tools.document_search import DocumentSearchTool
from tools.tool_manager import ToolManager


# Opens the DocuMind dashboard in the default browser.
def open_browser():
    try:
        print("Opening dashboard...")
        webbrowser.open(
            f"http://{config.APP_HOST}:{config.APP_PORT}"
        )
    except Exception as e:
        print(f"Browser error: {e}")


# Initializes application services, tools and starts the server.
def main():
    global config

    try:
        config = Config()

        llm_service = LLMService(config)
        vector_store = VectorStoreService(config)
        conversation_memory = ConversationMemoryService(max_turns=5)

        # Register available tools.
        document_search = DocumentSearchTool(
            vector_store=vector_store,
            top_k=config.RETRIEVER_TOP_K
        )

        tool_manager = ToolManager([
            document_search
        ])

        # Initialize the AI assistant with access to registered tools.
        assistant_service = AssistantService(
            llm_service = llm_service,
            tool_manager = tool_manager,
            system_message = config.SYSTEM_MESSAGE
        )

        app.state.config = config
        app.state.llm_service = llm_service
        app.state.vector_store = vector_store
        app.state.conversation_memory = conversation_memory
        app.state.tool_manager = tool_manager
        app.state.assistant_service = assistant_service

        # Open the dashboard shortly after the server starts.
        browser_timer = Timer(1.5, open_browser)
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
        for tool in tool_manager.tools.values():
            print(f"- {tool.name}")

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
