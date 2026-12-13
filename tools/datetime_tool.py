"""
Provides the current date and time to the assistant.
"""
import logging
from datetime import datetime
from langchain_core.tools import tool


logger = logging.getLogger(__name__)


@tool
def current_datetime() -> str:
    """Gets the current date and time in the local timezone.

    Use this whenever the user asks for the current time, date, day,
    or year, or when a question depends on knowing today's date
    (for example "is this still valid?" or "what's new this week?").

    """
    now = datetime.now()

    formatted = now.strftime("%A, %B %d, %Y at %I:%M %p")
    logger.info("[Tool] Datetime used: %s", formatted)

    return f"The current date and time is {formatted}."