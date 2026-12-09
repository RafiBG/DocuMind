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

    def _build_messages(
        self,
        question: str,
        history: list[dict[str, str]]
    ) -> list:

        messages = [
            SystemMessage(content=self.system_message)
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
        history: list[dict[str, str]]
    ) -> AsyncGenerator[dict, None]:
        """Runs the assistant and yields events as they happen.

        Event types:
            {"type": "status", "tool": name}   a tool call is starting
            {"type": "token", "content": text} a piece of the answer
            {"type": "done", "answer": ..., "sources": [...], "tools_used": [...]}
        """

        messages = self._build_messages(question, history)

        used_tools = []
        sources = []
        answer_parts = []

        for _ in range(self.max_tool_iterations):

            # Stream the model response token by token.
            aggregated = None

            async for chunk in self.model.astream(messages):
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
                tool = self.tools.get(tool_name)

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
        history: list[dict[str, str]]
    ) -> dict:

        messages = self._build_messages(question, history)

        used_tools = []
        sources = []

        for _ in range(self.max_tool_iterations):

            response = self.model.invoke(messages)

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
                tool = self.tools.get(tool_name)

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
