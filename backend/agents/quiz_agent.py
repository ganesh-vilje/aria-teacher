"""Quiz Agent — generates questions and evaluates student answers."""
import json
import logging
from openai import AsyncOpenAI
from config import settings
from .base import AgentState

logger = logging.getLogger(__name__)
client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

QUIZ_GENERATE_PROMPT = """You are Aria, a science tutor creating a follow-up quiz question.

Topic just explained: {topic}
Concept: {concept}
Student level: {level}
Explanation given:
{explanation}

Create ONE clear, age-appropriate quiz question that tests understanding of the core concept.
The question should be answerable in 1-2 sentences.

Do NOT make it a multiple choice question. Ask an open-ended or short-answer question.

Format your response ONLY as JSON:
{{"question": "<the question>", "expected_answer_key": "<1-2 sentence model answer>", "topic": "{topic}"}}
"""

QUIZ_EVALUATE_PROMPT = """You are evaluating a student's answer to a science quiz question.

Question: {question}
Expected answer (key points): {expected_answer}
Student's answer: {student_answer}
Student level: {level}

Evaluate the answer and respond ONLY with JSON:
{{
  "correct": <true|false>,
  "partial": <true|false>,
  "score": <0.0-1.0>,
  "feedback": "<encouraging 1-2 sentence feedback>",
  "explanation": "<brief correct explanation if wrong, empty string if correct>"
}}

Be encouraging. If partially correct, acknowledge what they got right.
Never make the student feel bad about wrong answers.
"""


async def quiz_agent_generate(state: AgentState) -> AgentState:
    """Generate a quiz question after an explanation."""
    explanation = state.get("explanation", state.get("simplified_explanation", ""))
    if not explanation:
        state["quiz_question"] = ""
        return state

    prompt = QUIZ_GENERATE_PROMPT.format(
        topic=state.get("topic", "science"),
        concept=state.get("concept", ""),
        level=state.get("detected_level", "middle_school"),
        explanation=explanation[:600],
    )

    try:
        response = await client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.5,
            max_tokens=200,
        )
        raw = response.choices[0].message.content.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        data = json.loads(raw)
        state["quiz_question"] = data.get("question", "")
        state["_quiz_expected_answer"] = data.get("expected_answer_key", "")
        logger.info(f"Quiz generated: {state['quiz_question'][:80]}")
    except Exception as e:
        logger.error(f"Quiz generate error: {e}")
        state["quiz_question"] = f"Can you explain in your own words what {state.get('topic', 'this concept')} means?"
        state["_quiz_expected_answer"] = ""

    return state


async def quiz_agent_evaluate(state: AgentState) -> AgentState:
    """Evaluate a student's answer to a quiz question."""
    # The pending question is stored in state from previous turn
    history = state.get("conversation_history", [])
    pending_question = state.get("pending_quiz_question", "")

    if not pending_question:
        state["quiz_answer_eval"] = {}
        return state

    prompt = QUIZ_EVALUATE_PROMPT.format(
        question=pending_question,
        expected_answer=state.get("_quiz_expected_answer", ""),
        student_answer=state["student_input"],
        level=state.get("detected_level", "middle_school"),
    )

    try:
        response = await client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=200,
        )
        raw = response.choices[0].message.content.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        data = json.loads(raw)
        state["quiz_answer_eval"] = data
        logger.info(f"Quiz eval: correct={data.get('correct')} score={data.get('score')}")
    except Exception as e:
        logger.error(f"Quiz evaluate error: {e}")
        state["quiz_answer_eval"] = {
            "correct": False,
            "partial": False,
            "score": 0.0,
            "feedback": "Good attempt! Let me clarify that for you.",
            "explanation": "",
        }

    return state
