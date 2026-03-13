"""Intent Agent — classifies what the student wants."""
import json
import logging
from openai import AsyncOpenAI
from config import settings
from .base import AgentState

logger = logging.getLogger(__name__)
client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

INTENT_PROMPT = """You are an intent classifier for a science tutor AI.

Given the student's message and conversation history, classify the intent.

Respond ONLY with valid JSON in this exact format:
{{
  "intent": "<explain|quiz|clarify|off_topic|check_answer|greeting|session_recap>",
  "topic": "<main topic if any, else empty string>",
  "concept": "<specific concept if any, else empty string>",
  "subject": "<biology|chemistry|physics|general|off_topic>",
  "is_confusion": <true|false>,
  "emotion": "<neutral|confused|frustrated|excited|bored>"
}}

Intent definitions:
- explain: student wants a concept explained
- quiz: student wants to be tested or asks for a quiz
- clarify: student is confused and wants clarification
- check_answer: student is answering a quiz question
- off_topic: unrelated to academics
- greeting: hello/hi/introduction
- session_recap: student asks what was covered previously

Conversation history (last 4 messages):
{history}

Student message: "{message}"
"""

async def intent_agent(state: AgentState) -> AgentState:
    """Classify student intent and extract topic/concept."""
    history = state.get("conversation_history", [])[-4:]
    history_text = "\n".join([f"{m['role'].upper()}: {m['content']}" for m in history])

    prompt = INTENT_PROMPT.format(
        history=history_text or "No history yet.",
        message=state["student_input"]
    )

    try:
        response = await client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=200,
        )
        raw = response.choices[0].message.content.strip()
        # Strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        data = json.loads(raw)

        state["intent"] = data.get("intent", "explain")
        state["topic"] = data.get("topic", "")
        state["concept"] = data.get("concept", "")
        state["subject"] = data.get("subject", "general")
        state["confusion_detected"] = data.get("is_confusion", False)
        state["emotion"] = data.get("emotion", "neutral")

        logger.info(f"Intent: {state['intent']} | Topic: {state['topic']} | Emotion: {state['emotion']}")
    except Exception as e:
        logger.error(f"Intent agent error: {e}")
        state["intent"] = "explain"
        state["topic"] = ""
        state["concept"] = ""
        state["subject"] = "general"
        state["confusion_detected"] = False
        state["emotion"] = "neutral"

    return state
