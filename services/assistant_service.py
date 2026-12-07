
"""
Coordinates the LLM, conversation history, and available tools.
"""
import logging
from typing import Any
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

            unique_sources[key] = source

        return list(unique_sources.values())
