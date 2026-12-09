"""
Receives user messages, retrieves conversation history,
and delegates response generation to AssistantService.
Provides both a regular JSON endpoint and a streaming endpoint.
"""
import json
import logging
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field


router = APIRouter()
logger = logging.getLogger(__name__)


class ChatRequest(BaseModel):
    """Defines the data required to send a chat message."""

    question: str = Field(min_length=1)
    conversation_id: str = Field(min_length=1, max_length=100)
    documents_only: bool = False

# send_message is NO use now that we have send_message_stream, but we keep it for backward compatibility.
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
            history = history,
            documents_only = chat_request.documents_only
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


@router.post("/stream")
async def send_message_stream(
    request: Request,
    chat_request: ChatRequest
):
    """Streams the answer token by token using Server-Sent Events."""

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

    async def event_stream():
        """Forwards assistant events as SSE messages."""

        answer_parts = []

        try:
            async for event in assistant.run_stream(
                question = question,
                history = history,
                documents_only = chat_request.documents_only
            ):
                if event["type"] == "token":
                    answer_parts.append(event["content"])

                yield f"data: {json.dumps(event)}\n\n"

                if event["type"] == "done":
                    # Save the completed exchange in conversation memory.
                    memory.add_exchange(
                        conversation_id = conversation_id,
                        question = question,
                        answer = "".join(answer_parts)
                    )

        except Exception:
            logger.exception("Failed to stream chat response.")

            error_event = {
                "type": "error",
                "detail": "An error occurred while processing your message."
            }

            yield f"data: {json.dumps(error_event)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type = "text/event-stream",
        headers = {
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )
