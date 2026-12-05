import json
from typing import Any

from langchain_core.messages import (
    SystemMessage,
    HumanMessage,
    AIMessage,
    ToolMessage
)

from services.llm_service import LLMService
from tools.tool_manager import ToolManager


class AssistantService:
    def __init__(
        self,
        llm_service: LLMService,
        tool_manager: ToolManager,
        system_message: str,
        max_tool_iterations: int = 5
    ):
        self.llm_service = llm_service
        self.tool_manager = tool_manager
        self.system_message = system_message
        self.max_tool_iterations = max_tool_iterations

        self.model = llm_service.bind_tools(
            tool_manager.get_schemas()
        )

    def _build_messages(
        self,
        question: str,
        history: list[dict[str, str]]
    ) -> list:

        messages = [
            SystemMessage(content=self.system_message)
        ]

        for message in history:
            if message["role"] == "user":
                messages.append(
                    HumanMessage(content=message["content"])
                )

            elif message["role"] == "assistant":
                messages.append(
                    AIMessage(content=message["content"])
                )

        messages.append(HumanMessage(content=question))

        return messages

    def _get_answer_text(self, content: Any) -> str:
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

            # No tool calls means the model has a normal response.
            if not response.tool_calls:
                return {
                    "answer": self._get_answer_text(response.content),
                    "sources": self._unique_sources(sources),
                    "tools_used": used_tools
                }

            # Keep the assistant's tool-call message in the conversation.
            messages.append(response)

            for tool_call in response.tool_calls:
                tool_name = tool_call["name"]
                arguments = tool_call["args"]
                tool_call_id = tool_call["id"]

                result = self.tool_manager.execute(
                    tool_name,
                    arguments
                )

                used_tools.append(tool_name)

                sources.extend(result.get("sources", []))

                messages.append(
                    ToolMessage(
                        content=json.dumps(result, ensure_ascii=False),
                        tool_call_id=tool_call_id
                    )
                )

        # After reaching the tool limit, request a final response
        # without allowing the model to request more tools.
        response = self.llm_service.model.invoke(messages)

        return {
            "answer": self._get_answer_text(response.content),
            "sources": self._unique_sources(sources),
            "tools_used": used_tools
        }

    @staticmethod
    def _unique_sources(sources: list[dict]) -> list[dict]:
        unique_sources = []
        seen = set()

        for source in sources:
            key = (source["source"], source["page"])

            if key not in seen:
                seen.add(key)
                unique_sources.append(source)

        return unique_sources
