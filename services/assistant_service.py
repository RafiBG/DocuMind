"""
Coordinates the LLM, conversation history, and available tools.
"""
import asyncio
import logging
from typing import Any, AsyncGenerator
from langchain_core.messages import (
    SystemMessage,
    HumanMessage,
    AIMessage,
    ToolMessage
)

from services.llm_service import LLMService


logger = logging.getLogger(__name__)

DOCUMENT_TOOL = "document_search"

# Replaces the general system message, which allows answering without documents.
DOCUMENTS_ONLY_MESSAGE = (
    "You are DocuMind, an assistant for technical documentation. "
    "Answer only from the uploaded documents, using the search results. "
    "Never use your own knowledge. "
    "If the answer is not in the documents, say that it was not found."
)


class AssistantService:
    def __init__(
        self,
        llm_service: LLMService,
        tools: list,
        system_message: str,
        max_tool_iterations: int = 5
    ):
        self.llm_service = llm_service
        self.system_message = system_message
        self.max_tool_iterations = max_tool_iterations

        # Store tools by name for quick lookup.
        self.tools = {
            tool.name: tool
            for tool in tools
        }

        # Create a model that can call the registered tools.
        self.model = llm_service.bind_tools(tools)

        # Documents-only mode: the model is never offered the web tools.
        self.document_tools = {
            name: tool
            for name, tool in self.tools.items()
            if name == DOCUMENT_TOOL
        }
        self.document_model = llm_service.bind_tools(
            list(self.document_tools.values())
        )

    def _setup(self, documents_only: bool) -> tuple:
        """Returns the model, the callable tools and the system message for a request."""

        if not documents_only:
            return self.model, self.tools, self.system_message

        return self.document_model, self.document_tools, DOCUMENTS_ONLY_MESSAGE

    def _forced_search(self, question: str, messages: list) -> list[dict]:
        """Searches the documents before the model is asked, so it cannot skip it."""

        call = {
            "name": DOCUMENT_TOOL,
            "args": {"query": question},
            "id": "forced_search",
            "type": "tool_call"
        }
        result = self.document_tools[DOCUMENT_TOOL].invoke(call)

        messages.append(AIMessage(content="", tool_calls=[call]))
        messages.append(result)

        return list(result.artifact.get("sources", []))

    def _build_messages(
        self,
        question: str,
        history: list[dict[str, str]],
        system_message: str
    ) -> list:

        messages = [
            SystemMessage(content=system_message)
        ]

        for message in history:
            role = message.get("role")
            content = message.get("content", "")

            if role == "user":
                messages.append(HumanMessage(content=content))

            elif role == "assistant":
                messages.append(AIMessage(content=content))

        messages.append(HumanMessage(content=question))

        return messages

    @staticmethod
    def _get_answer_text(content: Any) -> str:
        """Extracts readable text from an LLM response."""

        if isinstance(content, str):
            return content

        if isinstance(content, list):
            text_parts = []

            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    text_parts.append(part.get("text", ""))

            return "\n".join(text_parts)

        return str(content)

    @staticmethod
    def _chunk_text(chunk: Any) -> str:
        """Extracts readable text from a streamed chunk."""

        content = getattr(chunk, "content", "")

        if isinstance(content, str):
            return content

        if isinstance(content, list):
            text_parts = []

            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    text_parts.append(part.get("text", ""))

            return "".join(text_parts)

        return ""

    async def run_stream(
        self,
        question: str,
        history: list[dict[str, str]],
        documents_only: bool = False
    ) -> AsyncGenerator[dict, None]:
        """Runs the assistant and yields events as they happen.

        Event types:
            {"type": "status", "tool": name}   a tool call is starting
            {"type": "token", "content": text} a piece of the answer
            {"type": "done", "answer": ..., "sources": [...], "tools_used": [...]}
        """

        model, tools, system_message = self._setup(documents_only)
        messages = self._build_messages(question, history, system_message)

        used_tools = []
        sources = []
        answer_parts = []

        if documents_only and DOCUMENT_TOOL in tools:
            used_tools.append(DOCUMENT_TOOL)
            yield {"type": "status", "tool": DOCUMENT_TOOL}
            sources = await asyncio.to_thread(self._forced_search, question, messages)

        for _ in range(self.max_tool_iterations):

            # Stream the model response token by token.
            aggregated = None

            async for chunk in model.astream(messages):
                text = self._chunk_text(chunk)

                if text:
                    answer_parts.append(text)
                    yield {"type": "token", "content": text}

                # Chunks are combined so tool calls can be detected.
                aggregated = chunk if aggregated is None else aggregated + chunk

            # No tool calls means the answer is complete.
            if aggregated is None or not aggregated.tool_calls:
                break

            # Preserve the assistant message containing tool calls.
            messages.append(aggregated)

            for tool_call in aggregated.tool_calls:

                tool_name = tool_call["name"]
                tool = tools.get(tool_name)

                used_tools.append(tool_name)
                yield {"type": "status", "tool": tool_name}

                # Handle unknown tool names gracefully.
                if tool is None:
                    logger.warning("Unknown tool requested: %s", tool_name)

                    messages.append(
                        ToolMessage(
                            content=f"Tool '{tool_name}' is not available.",
                            tool_call_id=tool_call["id"]
                        )
                    )

                    continue

                try:
                    # Tools run in a worker thread so the stream stays responsive.
                    result = await asyncio.to_thread(tool.invoke, tool_call)

                    messages.append(result)

                    # Retrieve structured data separately from LLM content.
                    artifact = result.artifact

                    if isinstance(artifact, dict):
                        sources.extend(artifact.get("sources", []))

                except Exception:
                    logger.exception(
                        "Tool execution failed: %s",
                        tool_name
                    )

                    messages.append(
                        ToolMessage(
                            content = "The tool encountered an error while executing.",
                            tool_call_id = tool_call["id"]
                        )
                    )

        else:
            # Tool iteration limit reached.
            # Stream with the unbound model so it cannot request more tools.
            async for chunk in self.llm_service.model.astream(messages):
                text = self._chunk_text(chunk)

                if text:
                    answer_parts.append(text)
                    yield {"type": "token", "content": text}

        yield {
            "type": "done",
            "answer": "".join(answer_parts),
            "sources": self._unique_sources(sources),
            "tools_used": used_tools
        }

    def run(
        self,
        question: str,
        history: list[dict[str, str]],
        documents_only: bool = False
    ) -> dict:

        model, tools, system_message = self._setup(documents_only)
        messages = self._build_messages(question, history, system_message)

        used_tools = []
        sources = []

        if documents_only and DOCUMENT_TOOL in tools:
            used_tools.append(DOCUMENT_TOOL)
            sources = self._forced_search(question, messages)

        for _ in range(self.max_tool_iterations):

            response = model.invoke(messages)

            # The model has finished if it doesn't request any tools.
            if not response.tool_calls:
                return {
                    "answer": self._get_answer_text(response.content),
                    "sources": self._unique_sources(sources),
                    "tools_used": used_tools
                }

            # Preserve the assistant message containing tool calls.
            messages.append(response)

            for tool_call in response.tool_calls:

                tool_name = tool_call["name"]
                tool = tools.get(tool_name)

                used_tools.append(tool_name)

                # Handle unknown tool names gracefully.
                if tool is None:
                    logger.warning("Unknown tool requested: %s", tool_name)

                    messages.append(
                        ToolMessage(
                            content=f"Tool '{tool_name}' is not available.",
                            tool_call_id=tool_call["id"]
                        )
                    )

                    continue

                try:
                    # LangChain executes the tool and creates its ToolMessage.
                    result = tool.invoke(tool_call)

                    messages.append(result)

                    # Retrieve structured data separately from LLM content.
                    artifact = result.artifact

                    if isinstance(artifact, dict):
                        sources.extend(artifact.get("sources", []))

                except Exception:
                    logger.exception(
                        "Tool execution failed: %s",
                        tool_name
                    )

                    messages.append(
                        ToolMessage(
                            content = "The tool encountered an error while executing.",
                            tool_call_id = tool_call["id"]
                        )
                    )

        # Tool iteration limit reached.
        # Use the unbound model so it cannot request more tools.
        response = self.llm_service.model.invoke(messages)

        return {
            "answer": self._get_answer_text(response.content),
            "sources": self._unique_sources(sources),
            "tools_used": used_tools
        }

    @staticmethod
    def _unique_sources(sources: list[dict]) -> list[dict]:
        """Removes duplicate document and website sources."""

        unique_sources = {}

        for source in sources:
            if not isinstance(source, dict):
                continue

            if source.get("url"):
                key = ("web", source["url"])
            else:
                key = (
                    "document",
                    source.get("source"),
                    source.get("page")
                )

            seen = unique_sources.get(key)
            excerpt = source.get("excerpt")

            # Several chunks of one page become one source with all their text.
            if seen and excerpt:
                if excerpt not in seen.get("excerpt", ""):
                    seen["excerpt"] = f"{seen.get('excerpt', '')}\n...\n{excerpt}"
                continue

            unique_sources[key] = dict(source)

        return list(unique_sources.values())
