
import logging
from typing import Any
from tools.base_tool import BaseTool


logger = logging.getLogger(__name__)


class ToolManager:
    def __init__(self, tools: list[BaseTool] | None = None):
        self.tools: dict[str, BaseTool] = {}

        for tool in tools or []:
            self.register(tool)

    def register(self, tool: BaseTool) -> None:
        if tool.name in self.tools:
            raise ValueError(f"Tool already registered: {tool.name}")

        self.tools[tool.name] = tool

    def get_schemas(self) -> list[dict]:
        return [
            tool.get_schema()
            for tool in self.tools.values()
        ]

    def execute(
        self,
        name: str,
        arguments: dict[str, Any]
    ) -> dict[str, Any]:

        tool = self.tools.get(name)

        if tool is None:
            return {
                "success": False,
                "error": f"Unknown tool: {name}"
            }

        if not isinstance(arguments, dict):
            return {
                "success": False,
                "error": "Tool arguments must be an object."
            }

        try:
            return tool.execute(arguments)

        except Exception:
            logger.exception("Tool execution failed: %s", name)

            return {
                "success": False,
                "error": "The tool encountered an internal error."
            }
