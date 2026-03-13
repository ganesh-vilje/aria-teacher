"""Level Detection Agent — infers student's academic level."""
import json
import logging
from openai import AsyncOpenAI
from config import settings
from .base import AgentState

logger = logging.getLogger(__name__)
client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

LEVEL_PROMPT = """You are a student level detector for a science tutor.

Analyze the student's vocabulary, sentence complexity, and question depth.
Also consider their explicitly stated grade level and conversation history.

Explicit grade level set by student: {explicit_level}

Recent messages from student:
{messages}

Choose ONE level:
- elementary     (Grades 1-5, simple words, short sentences)
- middle_school  (Grades 6-8, some technical terms)
- high_school    (Grades 9-12, comfortable with formulas and concepts)
- college        (University level, technical depth expected)

Respond ONLY with valid JSON:
{{"level": "<elementary|middle_school|high_school|college>", "confidence": <0.0-1.0>, "reasoning": "<one sentence>"}}
"""

async def level_agent(state: AgentState) -> AgentState:
    """Detect or confirm student academic level."""
    ctx = state.get("student_context", {})
    explicit_level = ctx.get("grade_level", "middle_school")

    # Gather student messages from history
    history = state.get("conversation_history", [])
    student_messages = [m["content"] for m in history if m["role"] == "student"][-5:]
    student_messages.append(state["student_input"])
    messages_text = "\n".join(f"- {m}" for m in student_messages)

    # If we have less than 3 messages, trust the explicit level
    if len(student_messages) < 3:
        state["detected_level"] = explicit_level
        return state

    prompt = LEVEL_PROMPT.format(
        explicit_level=explicit_level,
        messages=messages_text
    )

    try:
        response = await client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=100,
        )
        raw = response.choices[0].message.content.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        data = json.loads(raw)
        confidence = data.get("confidence", 0.5)
        detected = data.get("level", explicit_level)

        # Only override explicit level if confidence is high
        if confidence >= 0.75:
            state["detected_level"] = detected
        else:
            state["detected_level"] = explicit_level

        logger.info(f"Level: {state['detected_level']} (confidence={confidence})")
    except Exception as e:
        logger.error(f"Level agent error: {e}")
        state["detected_level"] = explicit_level

    return state
