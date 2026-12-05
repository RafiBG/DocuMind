
"""
Chat API endpoint.

Receives user messages, retrieves conversation history,
and delegates response generation to AssistantService.
"""

import logging
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field


router = APIRouter()
logger = logging.getLogger(__name__)


class ChatRequest(BaseModel):
    """Defines the data required to send a chat message."""

    question: str = Field(min_length=1)
    conversation_id: str = Field(min_length=1, max_length=100)


@router.post("/")
def send_message(
    request: Request,
    chat_request: ChatRequest
):

    question = chat_request.question.strip()
    conversation_id = chat_request.conversation_id.strip()

    if not question:
        raise HTTPException(
            status_code = 400,
            detail = "Question cannot be empty."
        )

    # Retrieve application services.
    memory = request.app.state.conversation_memory
    assistant = request.app.state.assistant_service

    history = memory.get_history(conversation_id)

    try:
        result = assistant.run(
            question = question,
            history = history
        )

        answer = result["answer"]

        # Save the completed exchange in conversation memory.
        memory.add_exchange(
            conversation_id=conversation_id,
            question = question,
            answer = answer
        )

        return {
            "question": question,
            "answer": answer,
            "sources": result["sources"],
            "tools_used": result["tools_used"]
        }

    except Exception:
        logger.exception("Failed to process chat message.")

        raise HTTPException(
            status_code = 500,
            detail = "An error occurred while processing your message."
        )
