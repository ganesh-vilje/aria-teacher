"""Shared types and utilities for all agents."""
from typing import TypedDict, List, Optional, Literal
from pydantic import BaseModel


class StudentContext(BaseModel):
    student_id: str
    name: str = "Student"
    grade_level: str = "middle_school"  # elementary | middle_school | high_school | college
    language: str = "en"
    weak_topics: List[str] = []
    strong_topics: List[str] = []
    recent_topics: List[str] = []


class ConversationMessage(BaseModel):
    role: Literal["student", "assistant"]
    content: str
    intent: str = ""
    emotion: str = ""


class AgentState(TypedDict):
    """LangGraph shared state across all agents."""
    # Input
    student_input: str
    student_context: dict        # StudentContext serialized
    conversation_history: List[dict]  # List of ConversationMessage serialized
    session_id: str

    # Agent outputs
    intent: str                  # explain | quiz | clarify | off_topic | check_answer
    detected_level: str          # elementary | middle_school | high_school | college
    topic: str
    concept: str
    subject: str
    confusion_detected: bool
    emotion: str                 # neutral | confused | frustrated | excited | bored
    pending_quiz_question: str   # if we're waiting for a quiz answer
    quiz_answer_eval: dict       # {correct, feedback, explanation}

    # Generated content
    explanation: str
    simplified_explanation: str
    quiz_question: str
    rag_context: str

    # Final
    final_response: str
    should_quiz: bool
    should_simplify: bool
