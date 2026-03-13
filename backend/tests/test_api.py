"""API integration tests using httpx + pytest."""
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock, patch, MagicMock
import json


@pytest.fixture
def mock_db():
    """Mock database session."""
    db = AsyncMock()
    db.execute = AsyncMock(return_value=MagicMock(
        scalar_one_or_none=MagicMock(return_value=None),
        scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[])))
    ))
    db.add = MagicMock()
    db.flush = AsyncMock()
    return db


@pytest.fixture
def app_with_mocks():
    """App with DB and orchestrator mocked."""
    with patch("main.init_db", new_callable=AsyncMock), \
         patch("main.get_db") as mock_get_db, \
         patch("main.run_orchestrator") as mock_orch, \
         patch("main.load_student_context") as mock_ctx, \
         patch("main.get_session_history") as mock_hist, \
         patch("main.retrieve_context") as mock_rag, \
         patch("main.save_message", new_callable=AsyncMock), \
         patch("main.update_topic_score", new_callable=AsyncMock):

        from agents.base import StudentContext
        mock_ctx.return_value = StudentContext(
            student_id="test-student",
            name="Test Student",
            grade_level="middle_school",
        )
        mock_hist.return_value = []
        mock_rag.return_value = "Some relevant context about mitochondria."
        mock_orch.return_value = {
            "final_response": "Great question! Mitochondria are the powerhouse of the cell.",
            "intent": "explain",
            "topic": "mitochondria",
            "emotion": "neutral",
            "confusion_detected": False,
            "quiz_question": "What do mitochondria produce?",
        }

        db_mock = AsyncMock()
        db_mock.__aenter__ = AsyncMock(return_value=db_mock)
        db_mock.__aexit__ = AsyncMock(return_value=None)
        db_mock.execute = AsyncMock(return_value=MagicMock(
            scalar_one_or_none=MagicMock(return_value=None),
            scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[])))
        ))
        db_mock.add = MagicMock()
        db_mock.flush = AsyncMock()
        db_mock.commit = AsyncMock()
        db_mock.rollback = AsyncMock()
        db_mock.close = AsyncMock()

        async def mock_db_gen():
            yield db_mock

        mock_get_db.return_value = mock_db_gen()

        from main import app
        yield app


@pytest.mark.asyncio
async def test_health_check(app_with_mocks):
    async with AsyncClient(transport=ASGITransport(app=app_with_mocks), base_url="http://test") as client:
        response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"


@pytest.mark.asyncio
async def test_chat_returns_response(app_with_mocks):
    async with AsyncClient(transport=ASGITransport(app=app_with_mocks), base_url="http://test") as client:
        response = await client.post("/chat", json={
            "session_id": "test-session",
            "student_id": "test-student",
            "message": "What is mitochondria?",
        })
    assert response.status_code == 200
    data = response.json()
    assert "response" in data
    assert "mitochondria" in data["response"].lower() or "powerhouse" in data["response"].lower()
    assert data["intent"] == "explain"


@pytest.mark.asyncio
async def test_chat_off_topic(app_with_mocks):
    with patch("main.run_orchestrator") as mock_orch:
        mock_orch.return_value = {
            "final_response": "I'm your science tutor! I can't help with that.",
            "intent": "off_topic",
            "topic": "",
            "emotion": "neutral",
            "confusion_detected": False,
            "quiz_question": "",
        }
        async with AsyncClient(transport=ASGITransport(app=app_with_mocks), base_url="http://test") as client:
            response = await client.post("/chat", json={
                "session_id": "test-session",
                "student_id": "test-student",
                "message": "Who won the football match?",
            })
    assert response.status_code == 200
    data = response.json()
    assert data["intent"] == "off_topic"


@pytest.mark.asyncio
async def test_chat_with_pending_quiz(app_with_mocks):
    with patch("main.run_orchestrator") as mock_orch, \
         patch("main.save_quiz_result", new_callable=AsyncMock):
        mock_orch.return_value = {
            "final_response": "Correct! Mitochondria produce energy.",
            "intent": "check_answer",
            "topic": "mitochondria",
            "emotion": "excited",
            "confusion_detected": False,
            "quiz_question": "",
            "quiz_answer_eval": {"correct": True, "feedback": "Great!", "explanation": ""},
        }
        async with AsyncClient(transport=ASGITransport(app=app_with_mocks), base_url="http://test") as client:
            response = await client.post("/chat", json={
                "session_id": "test-session",
                "student_id": "test-student",
                "message": "They produce energy",
                "pending_quiz_question": "What do mitochondria produce?",
            })
    assert response.status_code == 200
    data = response.json()
    assert data["intent"] == "check_answer"
