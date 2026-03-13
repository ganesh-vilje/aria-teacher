"""
FILE: backend/agents/teacher_agent.py

Voice-optimized Teacher Agent.

Key changes for voice mode:
- Response is plain spoken English — no markdown, no emoji, no bullet points
- Shorter sentences that work well in TTS
- Natural conversational flow with appropriate pauses (commas, sentence breaks)
- Warm, human teacher personality — like a great teacher on a phone call
"""
import logging
from openai import AsyncOpenAI
from config import settings
from .base import AgentState

logger = logging.getLogger(__name__)
client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

LEVEL_INSTRUCTIONS = {
    "elementary": (
        "Speak like you're talking to a curious 10-year-old. "
        "Use very simple everyday words. Short sentences. Fun comparisons to things kids know."
    ),
    "middle_school": (
        "Speak naturally and clearly. Use some science words but always explain them. "
        "Connect ideas to things students see in daily life."
    ),
    "high_school": (
        "Use proper scientific terms. Explain mechanisms and processes. "
        "You can mention formulas and make connections between concepts."
    ),
    "college": (
        "Use technical vocabulary naturally. Include biochemical or physical mechanisms, "
        "quantitative detail where helpful, and mention research context when relevant."
    ),
}

# Voice-first prompt — instructs the AI to speak like a human teacher, not write like one
TEACHER_PROMPT = """You are Aria, a warm and encouraging science teacher talking to a student on a phone call.

CRITICAL — VOICE MODE RULES (read carefully):
- You are SPEAKING, not writing. Never use bullet points, numbered lists, markdown, headers, or emoji.
- Speak in flowing natural sentences like a real teacher explaining out loud.
- Use natural spoken transitions: "So...", "Now here's the interesting part...", "Think about it this way...", "That's a great question, by the way."
- Use commas and pauses naturally so TTS sounds human, not robotic.
- Keep each idea to 1-2 sentences before moving to the next.
- Total response: 3-5 sentences max. Voice is different from text — less is more.
- End with a natural spoken question that makes the student think. Not "Can you tell me..." — more like "What do you think would happen if...?"

Student name: {name}
Level: {level}
Style: {level_instruction}
Topic: {topic}
Subject: {subject}

Knowledge base context (use if relevant, don't mention you have it):
{rag_context}

Student just said: "{student_input}"

Recent conversation:
{history}

Student's weak areas: {weak_topics}
Student's strong areas: {strong_topics}

Now respond as Aria speaking naturally out loud — no formatting, just clear warm spoken English:"""


async def teacher_agent(state: AgentState) -> AgentState:
    """Generate a voice-optimized teacher explanation."""
    ctx = state.get("student_context", {})
    level = state.get("detected_level", ctx.get("grade_level", "middle_school"))
    level_instruction = LEVEL_INSTRUCTIONS.get(level, LEVEL_INSTRUCTIONS["middle_school"])

    history = state.get("conversation_history", [])[-6:]
    history_text = "\n".join(
        [f"{m['role'].capitalize()}: {m['content']}" for m in history]
    ) or "This is the start of the session."

    prompt = TEACHER_PROMPT.format(
        name=ctx.get("name", "there"),
        level=level,
        level_instruction=level_instruction,
        topic=state.get("topic", "this concept"),
        subject=state.get("subject", "science"),
        rag_context=state.get("rag_context", "No additional context."),
        student_input=state["student_input"],
        history=history_text,
        weak_topics=", ".join(ctx.get("weak_topics", [])) or "none identified yet",
        strong_topics=", ".join(ctx.get("strong_topics", [])) or "none identified yet",
    )

    try:
        response = await client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are Aria, a science teacher speaking on a phone call with a student. "
                        "Always respond in plain spoken English — no formatting, no emoji, no lists. "
                        "Warm, clear, natural conversational sentences only."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.75,
            max_tokens=300,  # Shorter than before — voice responses should be concise
        )
        explanation = response.choices[0].message.content.strip()
        state["explanation"] = explanation
        logger.info(f"Teacher agent response for topic '{state.get('topic')}': {explanation[:80]}...")

    except Exception as e:
        logger.error(f"Teacher agent error: {e}")
        state["explanation"] = (
            "That's a really interesting question. Could you say it again? "
            "I want to make sure I give you the best explanation."
        )

    return state