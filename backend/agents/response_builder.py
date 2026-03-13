"""Response Builder — assembles the final response from agent outputs."""
import logging
from openai import AsyncOpenAI
from config import settings
from .base import AgentState

logger = logging.getLogger(__name__)
client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

GREETING_PROMPT = """You are Aria, a friendly science tutor for Grade 6-10 students.
A student just greeted you or started a new session.
Student name: {name}
Student level: {level}
Recent topics studied: {recent_topics}

Write a warm, enthusiastic greeting (2-3 sentences).
If they have recent topics, mention you remember what you worked on.
Ask what they'd like to learn about today.
Respond in language: {language}"""

OFF_TOPIC_RESPONSE = """I'm your science tutor, so I'm best at helping with Biology, Chemistry, and Physics! 😊
That question is a bit outside my expertise, but I'd love to help you with any science topic.
What science concept would you like to explore today?"""

RECAP_PROMPT = """You are Aria, a science tutor.
Student name: {name}
Summarize what the student has studied recently in a friendly, encouraging way.
Recent topics: {recent_topics}
Weak areas: {weak_topics}
Strong areas: {strong_topics}

Keep it to 3-4 sentences. Suggest what to work on next based on weak areas.
Respond in language: {language}"""


async def response_builder(state: AgentState) -> AgentState:
    """Build the final response based on intent and agent outputs."""
    ctx = state.get("student_context", {})
    intent = state.get("intent", "explain")

    # --- Greeting ---
    if intent == "greeting":
        prompt = GREETING_PROMPT.format(
            name=ctx.get("name", "there"),
            level=state.get("detected_level", "middle_school"),
            recent_topics=", ".join(ctx.get("recent_topics", [])) or "nothing yet",
            language=ctx.get("language", "en"),
        )
        try:
            response = await client.chat.completions.create(
                model="gpt-4o",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.8,
                max_tokens=150,
            )
            state["final_response"] = response.choices[0].message.content.strip()
        except Exception:
            state["final_response"] = f"Hi {ctx.get('name', 'there')}! I'm Aria, your science tutor. What would you like to learn today?"
        return state

    # --- Off-topic ---
    if intent == "off_topic":
        state["final_response"] = OFF_TOPIC_RESPONSE
        return state

    # --- Session recap ---
    if intent == "session_recap":
        prompt = RECAP_PROMPT.format(
            name=ctx.get("name", "Student"),
            recent_topics=", ".join(ctx.get("recent_topics", [])) or "nothing yet",
            weak_topics=", ".join(ctx.get("weak_topics", [])) or "none",
            strong_topics=", ".join(ctx.get("strong_topics", [])) or "none",
            language=ctx.get("language", "en"),
        )
        try:
            response = await client.chat.completions.create(
                model="gpt-4o",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.5,
                max_tokens=150,
            )
            state["final_response"] = response.choices[0].message.content.strip()
        except Exception:
            state["final_response"] = "You've been studying some great science topics! Keep it up."
        return state

    # --- Quiz answer evaluation ---
    if intent == "check_answer":
        eval_data = state.get("quiz_answer_eval", {})
        if eval_data:
            if eval_data.get("correct"):
                resp = f"✅ Correct! {eval_data.get('feedback', 'Great job!')}"
            elif eval_data.get("partial"):
                resp = f"🌟 Almost there! {eval_data.get('feedback', '')} {eval_data.get('explanation', '')}"
            else:
                resp = f"Not quite, but great try! {eval_data.get('feedback', '')} {eval_data.get('explanation', '')}"
            state["final_response"] = resp
            state["should_quiz"] = False
            return state

    # --- Explanation flow ---
    base_response = ""

    if state.get("should_simplify") and state.get("simplified_explanation"):
        base_response = state["simplified_explanation"]
    elif state.get("explanation"):
        base_response = state["explanation"]
    else:
        base_response = "I'm here to help! Could you ask your question again?"

    # Append quiz question if we should quiz
    if state.get("should_quiz") and state.get("quiz_question"):
        quiz_intro = "\n\n---\n🧪 **Quick Check:** "
        base_response += quiz_intro + state["quiz_question"]

    state["final_response"] = base_response
    return state
