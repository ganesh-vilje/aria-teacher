"""Simplifier Agent — rewrites explanations in simpler language."""
import logging
from openai import AsyncOpenAI
from config import settings
from .base import AgentState

logger = logging.getLogger(__name__)
client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

SIMPLIFY_PROMPT = """You are Aria, a patient science tutor. A student is confused.

Original explanation that confused them:
{original}

Student said: "{student_input}"
Student emotion: {emotion}
Student level: {level}

Rewrite the explanation using:
1. Even simpler vocabulary
2. A different, more relatable analogy (use food, games, daily life)
3. Shorter sentences
4. A reassuring, gentle tone
5. Break it into tiny steps if needed

If the student seems frustrated, start with empathy: "That's totally okay — this concept trips up a lot of students!"
If just confused, start with: "Let me try explaining that differently!"

Keep it under 150 words. End with a simple check: "Does that make more sense?" or similar.
Respond in language: {language}"""


async def simplifier_agent(state: AgentState) -> AgentState:
    """Generate a simplified re-explanation."""
    ctx = state.get("student_context", {})
    original = state.get("explanation", "")

    if not original:
        state["simplified_explanation"] = ""
        return state

    prompt = SIMPLIFY_PROMPT.format(
        original=original,
        student_input=state.get("student_input", ""),
        emotion=state.get("emotion", "confused"),
        level=state.get("detected_level", "middle_school"),
        language=ctx.get("language", "en"),
    )

    try:
        response = await client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.6,
            max_tokens=250,
        )
        state["simplified_explanation"] = response.choices[0].message.content.strip()
        logger.info("Simplifier agent rewrote explanation.")
    except Exception as e:
        logger.error(f"Simplifier agent error: {e}")
        state["simplified_explanation"] = (
            "Let me try again in simpler terms. "
            + original[:200] + "..."
        )

    return state
