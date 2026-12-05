
"""
Handles communication with the configured language model
and provides support for tool calling.
"""
from langchain_openai import ChatOpenAI
from config import Config


class LLMService:

    def __init__(self, config: Config):
        self.config = config

        # Initialize the base model without tools.
        self.model = ChatOpenAI(
            base_url = config.LLM_BASE_URL,
            api_key = config.API_KEY,
            model = config.MODEL,
            temperature = config.TEMPERATURE,
            max_tokens = config.MAX_TOKENS,
            use_responses_api = False
        )

    def bind_tools(self, tools: list[dict]):
        """Returns a model configured with the available tools."""

        return self.model.bind_tools(
            tools,
            tool_choice = "auto"
        )

    def generate(self, prompt: str, system_message: str | None = None) -> str:
        """Generates a normal response without tool calling."""

        if system_message is None:
            system_message = self.config.SYSTEM_MESSAGE

        response = self.model.invoke([
            ("system", system_message),
            ("human", prompt)
        ])

        return response.content
