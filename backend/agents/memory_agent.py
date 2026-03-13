"""Memory Agent — reads/writes student learning profile from PostgreSQL."""
import json
import logging
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from db.models import Student, StudentTopic, Session, Message, QuizResult
from .base import AgentState, StudentContext

logger = logging.getLogger(__name__)


async def load_student_context(student_id: str, db: AsyncSession) -> StudentContext:
    """Load student profile from DB."""
    result = await db.execute(select(Student).where(Student.id == student_id))
    student = result.scalar_one_or_none()

    if not student:
        return StudentContext(student_id=student_id)

    # Load topics
    topics_result = await db.execute(
        select(StudentTopic).where(StudentTopic.student_id == student_id)
    )
    topics = topics_result.scalars().all()

    weak = [t.topic for t in topics if t.score < 0.4]
    strong = [t.topic for t in topics if t.score >= 0.7]
    recent = sorted(topics, key=lambda t: t.last_seen, reverse=True)[:5]
    recent_topics = [t.topic for t in recent]

    return StudentContext(
        student_id=student_id,
        name=student.name,
        grade_level=student.grade_level,
        language=student.language,
        weak_topics=weak,
        strong_topics=strong,
        recent_topics=recent_topics,
    )


async def save_message(session_id: str, role: str, content: str,
                       intent: str = "", emotion: str = "", db: AsyncSession = None):
    """Persist a message to DB."""
    if not db:
        return
    msg = Message(
        session_id=session_id,
        role=role,
        content=content,
        intent=intent,
        emotion=emotion,
    )
    db.add(msg)
    await db.flush()


async def update_topic_score(student_id: str, topic: str, subject: str,
                              score_delta: float, db: AsyncSession):
    """Update or create a topic score for the student."""
    result = await db.execute(
        select(StudentTopic).where(
            StudentTopic.student_id == student_id,
            StudentTopic.topic == topic.lower()
        )
    )
    existing = result.scalar_one_or_none()

    if existing:
        new_score = max(0.0, min(1.0, existing.score + score_delta))
        existing.score = new_score
        existing.times_seen += 1
        existing.last_seen = datetime.utcnow()
    else:
        topic_obj = StudentTopic(
            student_id=student_id,
            topic=topic.lower(),
            subject=subject,
            score=max(0.0, min(1.0, 0.5 + score_delta)),
            times_seen=1,
        )
        db.add(topic_obj)
    await db.flush()


async def save_quiz_result(student_id: str, session_id: str, topic: str,
                            question: str, answer: str, correct: bool,
                            feedback: str, db: AsyncSession):
    """Save a quiz result."""
    result = QuizResult(
        student_id=student_id,
        session_id=session_id,
        topic=topic,
        question=question,
        student_answer=answer,
        correct=correct,
        feedback=feedback,
    )
    db.add(result)
    await db.flush()


async def get_session_history(session_id: str, db: AsyncSession, limit: int = 20) -> list:
    """Load message history for a session."""
    result = await db.execute(
        select(Message)
        .where(Message.session_id == session_id)
        .order_by(Message.created_at.asc())
        .limit(limit)
    )
    messages = result.scalars().all()
    return [{"role": m.role, "content": m.content, "intent": m.intent, "emotion": m.emotion}
            for m in messages]


async def summarize_and_trim_history(session_id: str, db: AsyncSession,
                                      openai_client, max_messages: int = 30) -> str:
    """Summarize old messages when history is too long."""
    from openai import AsyncOpenAI
    from config import settings

    history = await get_session_history(session_id, db, limit=max_messages + 10)
    if len(history) <= max_messages:
        return ""

    # Summarize oldest messages
    old_messages = history[:-max_messages]
    text = "\n".join([f"{m['role'].upper()}: {m['content']}" for m in old_messages])

    try:
        client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        response = await client.chat.completions.create(
            model="gpt-4o",
            messages=[{
                "role": "user",
                "content": f"Summarize this tutoring session in 3-4 sentences:\n{text}"
            }],
            max_tokens=150,
        )
        summary = response.choices[0].message.content.strip()
        return summary
    except Exception as e:
        logger.error(f"Summary error: {e}")
        return ""
