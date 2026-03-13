"""Confusion Detection Agent — detects confusion signals in text/voice."""
import re
import logging
from .base import AgentState

logger = logging.getLogger(__name__)

# Keyword patterns that signal confusion
CONFUSION_PATTERNS = [
    r"\bdon'?t understand\b",
    r"\bconfus(ed|ing)\b",
    r"\bwhat do you mean\b",
    r"\bwhat\?\b",
    r"\bhuh\b",
    r"\bi'?m lost\b",
    r"\btoo hard\b",
    r"\btoo difficult\b",
    r"\bdon'?t get it\b",
    r"\bmake no sense\b",
    r"\bmakes no sense\b",
    r"\bnot following\b",
    r"\bsay that again\b",
    r"\brepeat that\b",
    r"\bexplain again\b",
    r"\bexplain it again\b",
    r"\bstill confused\b",
    r"\bwhat is\b.*\?$",  # very basic question after explanation
    r"\bsimpler\b",
    r"\bsimple\b",
    r"\beasier\b",
    r"\bi (don'?t|do not) (know|understand|get)\b",
]

FRUSTRATION_PATTERNS = [
    r"\bthis is (hard|difficult|impossible|stupid|boring)\b",
    r"\bi give up\b",
    r"\bi hate (this|science|school)\b",
    r"\bnever mind\b",
    r"\bforget it\b",
    r"\bi (can'?t|cannot) do this\b",
    r"\btoo much\b",
]

def detect_confusion_from_text(text: str) -> tuple[bool, str]:
    """Returns (is_confused, emotion)."""
    text_lower = text.lower().strip()

    for pattern in FRUSTRATION_PATTERNS:
        if re.search(pattern, text_lower):
            return True, "frustrated"

    for pattern in CONFUSION_PATTERNS:
        if re.search(pattern, text_lower):
            return True, "confused"

    # Very short responses after an explanation may indicate disengagement
    word_count = len(text_lower.split())
    if word_count <= 2 and text_lower in ["ok", "okay", "hmm", "uh", "yeah", "alright", "i see"]:
        return False, "bored"

    return False, "neutral"


async def confusion_agent(state: AgentState) -> AgentState:
    """Detect confusion/frustration and update state."""
    text = state.get("student_input", "")
    is_confused, emotion = detect_confusion_from_text(text)

    # Don't overwrite if intent_agent already detected it
    if not state.get("confusion_detected"):
        state["confusion_detected"] = is_confused

    # Emotion from this agent takes lower priority than intent agent
    if state.get("emotion", "neutral") == "neutral":
        state["emotion"] = emotion

    state["should_simplify"] = state["confusion_detected"]

    logger.info(f"Confusion: {state['confusion_detected']} | Emotion: {state['emotion']}")
    return state
