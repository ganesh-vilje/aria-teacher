"""Unit tests for all agents with mocked LLM calls."""
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch


# ── Intent Agent ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_intent_agent_explain():
    with patch("agents.intent_agent.client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=MagicMock(
            choices=[MagicMock(message=MagicMock(content='{"intent":"explain","topic":"mitochondria","concept":"energy production","subject":"biology","is_confusion":false,"emotion":"neutral"}'))]
        ))
        from agents.intent_agent import intent_agent
        state = {
            "student_input": "What is mitochondria?",
            "conversation_history": [],
        }
        result = await intent_agent(state)
        assert result["intent"] == "explain"
        assert result["topic"] == "mitochondria"
        assert result["emotion"] == "neutral"


@pytest.mark.asyncio
async def test_intent_agent_confusion():
    with patch("agents.intent_agent.client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=MagicMock(
            choices=[MagicMock(message=MagicMock(content='{"intent":"clarify","topic":"mitochondria","concept":"","subject":"biology","is_confusion":true,"emotion":"confused"}'))]
        ))
        from agents.intent_agent import intent_agent
        state = {
            "student_input": "I don't understand what you said",
            "conversation_history": [],
        }
        result = await intent_agent(state)
        assert result["confusion_detected"] is True
        assert result["emotion"] == "confused"


@pytest.mark.asyncio
async def test_intent_agent_off_topic():
    with patch("agents.intent_agent.client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=MagicMock(
            choices=[MagicMock(message=MagicMock(content='{"intent":"off_topic","topic":"","concept":"","subject":"off_topic","is_confusion":false,"emotion":"neutral"}'))]
        ))
        from agents.intent_agent import intent_agent
        state = {
            "student_input": "Who won the football match?",
            "conversation_history": [],
        }
        result = await intent_agent(state)
        assert result["intent"] == "off_topic"


# ── Confusion Agent ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_confusion_agent_detects_confusion():
    from agents.confusion_agent import confusion_agent
    state = {
        "student_input": "I don't understand this at all",
        "confusion_detected": False,
        "emotion": "neutral",
    }
    result = await confusion_agent(state)
    assert result["confusion_detected"] is True
    assert result["should_simplify"] is True


@pytest.mark.asyncio
async def test_confusion_agent_detects_frustration():
    from agents.confusion_agent import confusion_agent
    state = {
        "student_input": "This is too hard I give up",
        "confusion_detected": False,
        "emotion": "neutral",
    }
    result = await confusion_agent(state)
    assert result["confusion_detected"] is True
    assert result["emotion"] == "frustrated"


@pytest.mark.asyncio
async def test_confusion_agent_no_confusion():
    from agents.confusion_agent import confusion_agent
    state = {
        "student_input": "What is photosynthesis?",
        "confusion_detected": False,
        "emotion": "neutral",
    }
    result = await confusion_agent(state)
    assert result["confusion_detected"] is False
    assert result["should_simplify"] is False


# ── Level Agent ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_level_agent_uses_explicit_level_with_short_history():
    from agents.level_agent import level_agent
    state = {
        "student_input": "What is gravity?",
        "conversation_history": [{"role": "student", "content": "hello"}],
        "student_context": {"grade_level": "high_school"},
        "detected_level": "high_school",
    }
    result = await level_agent(state)
    assert result["detected_level"] == "high_school"


@pytest.mark.asyncio
async def test_level_agent_detects_elementary():
    with patch("agents.level_agent.client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=MagicMock(
            choices=[MagicMock(message=MagicMock(content='{"level":"elementary","confidence":0.85,"reasoning":"Very simple vocabulary"}'))]
        ))
        from agents.level_agent import level_agent
        history = [{"role": "student", "content": f"msg {i}"} for i in range(5)]
        state = {
            "student_input": "what is plant",
            "conversation_history": history,
            "student_context": {"grade_level": "middle_school"},
            "detected_level": "middle_school",
        }
        result = await level_agent(state)
        assert result["detected_level"] == "elementary"


# ── Teacher Agent ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_teacher_agent_generates_explanation():
    with patch("agents.teacher_agent.client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=MagicMock(
            choices=[MagicMock(message=MagicMock(content=(
                "🔹 Definition: Mitochondria are organelles in cells.\n"
                "🔹 Analogy: Think of them like power plants.\n"
                "🔹 Example: Without them, cells cannot work.\n"
                "🔹 Key Takeaway: They make energy for cells.\n"
                "What do you think would happen without mitochondria?"
            )))]
        ))
        from agents.teacher_agent import teacher_agent
        state = {
            "student_input": "What is mitochondria?",
            "student_context": {"name": "Test", "grade_level": "middle_school", "language": "en", "weak_topics": [], "strong_topics": []},
            "detected_level": "middle_school",
            "topic": "mitochondria",
            "concept": "energy production",
            "subject": "biology",
            "rag_context": "",
            "conversation_history": [],
        }
        result = await teacher_agent(state)
        assert "mitochondria" in result["explanation"].lower() or "power plant" in result["explanation"].lower()


# ── Quiz Agent ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_quiz_agent_generates_question():
    with patch("agents.quiz_agent.client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=MagicMock(
            choices=[MagicMock(message=MagicMock(content='{"question":"What is the main job of mitochondria?","expected_answer_key":"Mitochondria produce ATP energy for the cell.","topic":"mitochondria"}'))]
        ))
        from agents.quiz_agent import quiz_agent_generate
        state = {
            "topic": "mitochondria",
            "concept": "energy",
            "detected_level": "middle_school",
            "explanation": "Mitochondria make energy for the cell...",
            "simplified_explanation": "",
        }
        result = await quiz_agent_generate(state)
        assert "mitochondria" in result["quiz_question"].lower()


@pytest.mark.asyncio
async def test_quiz_agent_evaluates_correct_answer():
    with patch("agents.quiz_agent.client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=MagicMock(
            choices=[MagicMock(message=MagicMock(content='{"correct":true,"partial":false,"score":1.0,"feedback":"Excellent! You got it!","explanation":""}'))]
        ))
        from agents.quiz_agent import quiz_agent_evaluate
        state = {
            "student_input": "Mitochondria produce energy for the cell",
            "pending_quiz_question": "What is the main job of mitochondria?",
            "_quiz_expected_answer": "Mitochondria produce ATP energy.",
            "detected_level": "middle_school",
            "conversation_history": [],
        }
        result = await quiz_agent_evaluate(state)
        assert result["quiz_answer_eval"]["correct"] is True


@pytest.mark.asyncio
async def test_quiz_agent_evaluates_wrong_answer():
    with patch("agents.quiz_agent.client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=MagicMock(
            choices=[MagicMock(message=MagicMock(content='{"correct":false,"partial":false,"score":0.0,"feedback":"Good try! Not quite.","explanation":"Mitochondria produce energy, not oxygen."}'))]
        ))
        from agents.quiz_agent import quiz_agent_evaluate
        state = {
            "student_input": "They make oxygen",
            "pending_quiz_question": "What do mitochondria produce?",
            "_quiz_expected_answer": "ATP energy.",
            "detected_level": "middle_school",
            "conversation_history": [],
        }
        result = await quiz_agent_evaluate(state)
        assert result["quiz_answer_eval"]["correct"] is False
        assert "oxygen" in result["quiz_answer_eval"]["explanation"].lower() or "energy" in result["quiz_answer_eval"]["explanation"].lower()


# ── Simplifier Agent ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_simplifier_agent_rewrites_explanation():
    with patch("agents.simplifier_agent.client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=MagicMock(
            choices=[MagicMock(message=MagicMock(content="That's okay! Think of mitochondria like a tiny battery inside each cell. Does that make more sense?"))]
        ))
        from agents.simplifier_agent import simplifier_agent
        state = {
            "student_input": "I don't understand",
            "student_context": {"language": "en"},
            "detected_level": "elementary",
            "emotion": "confused",
            "explanation": "Mitochondria generate ATP through oxidative phosphorylation.",
        }
        result = await simplifier_agent(state)
        assert len(result["simplified_explanation"]) > 10
