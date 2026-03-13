"""
FILE: backend/main.py
"""
import asyncio
import json
import logging
import uuid
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from config import settings
from db.database import init_db, get_db
from db.models import Student, Session as DBSession, Message
from agents.orchestrator import run_orchestrator, run_orchestrator_stream
from agents.base import StudentContext
from agents.memory_agent import (
    load_student_context, save_message, update_topic_score,
    save_quiz_result, get_session_history,
)
from voice.tts import get_tts

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="AI Teacher Assistant", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup():
    await init_db()
    logger.info("AI Teacher Assistant started.")


import bcrypt


# ── Pydantic Schemas ──────────────────────────────────────────────────────────

class StudentSignupRequest(BaseModel):
    name: str
    email: str
    password: str
    grade_level: str = "middle_school"
    language: str = "en"

class StudentLoginRequest(BaseModel):
    email: str
    password: str

class CreateStudentRequest(BaseModel):
    name: str
    grade_level: str = "middle_school"
    language: str = "en"

class StudentResponse(BaseModel):
    id: str
    name: str
    email: str
    grade_level: str
    language: str
    created_at: str

class CreateSessionRequest(BaseModel):
    student_id: str

class SessionResponse(BaseModel):
    session_id: str
    student_id: str
    created_at: str

class ChatRequest(BaseModel):
    session_id: str
    student_id: str
    message: str
    pending_quiz_question: Optional[str] = ""

class ChatResponse(BaseModel):
    response: str
    intent: str
    topic: str
    emotion: str
    confusion_detected: bool
    quiz_question: str
    session_id: str

class EndSessionRequest(BaseModel):
    session_id: str
    student_id: str

class StudentProfileResponse(BaseModel):
    student_id: str
    name: str
    grade_level: str
    language: str
    weak_topics: list
    strong_topics: list
    recent_topics: list
    total_sessions: int
    total_quiz_correct: int
    total_quiz_attempted: int


# ── Auth Endpoints ────────────────────────────────────────────────────────────

@app.post("/auth/signup", response_model=StudentResponse)
async def signup(req: StudentSignupRequest, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Student).where(Student.email == req.email))
    if res.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email already registered")
    hashed = await asyncio.to_thread(
        bcrypt.hashpw, req.password.encode('utf-8'), bcrypt.gensalt()
    )
    student = Student(
        id=str(uuid.uuid4()),
        name=req.name,
        email=req.email,
        password_hash=hashed.decode('utf-8'),
        grade_level=req.grade_level,
        language=req.language,
    )
    db.add(student)
    await db.commit()
    await db.refresh(student)
    return StudentResponse(
        id=student.id, name=student.name, email=student.email,
        grade_level=student.grade_level, language=student.language,
        created_at=student.created_at.isoformat(),
    )


@app.post("/auth/login", response_model=StudentResponse)
async def login(req: StudentLoginRequest, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Student).where(Student.email == req.email))
    student = res.scalar_one_or_none()
    if not student:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    is_valid = await asyncio.to_thread(
        bcrypt.checkpw, req.password.encode('utf-8'), student.password_hash.encode('utf-8')
    )
    if not is_valid:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return StudentResponse(
        id=student.id, name=student.name, email=student.email,
        grade_level=student.grade_level, language=student.language,
        created_at=student.created_at.isoformat(),
    )


# ── Student Endpoints ─────────────────────────────────────────────────────────

@app.post("/student", response_model=StudentResponse)
async def create_student(req: CreateStudentRequest, db: AsyncSession = Depends(get_db)):
    student = Student(
        id=str(uuid.uuid4()),
        name=req.name,
        grade_level=req.grade_level,
        language=req.language,
    )
    db.add(student)
    await db.flush()
    return StudentResponse(
        id=student.id, name=student.name, email="",
        grade_level=student.grade_level, language=student.language,
        created_at=student.created_at.isoformat(),
    )


@app.get("/student/{student_id}/profile", response_model=StudentProfileResponse)
async def get_student_profile(student_id: str, db: AsyncSession = Depends(get_db)):
    ctx = await load_student_context(student_id, db)
    sessions_result = await db.execute(select(DBSession).where(DBSession.student_id == student_id))
    total_sessions = len(sessions_result.scalars().all())
    from db.models import QuizResult
    quiz_result = await db.execute(select(QuizResult).where(QuizResult.student_id == student_id))
    quiz_rows = quiz_result.scalars().all()
    return StudentProfileResponse(
        student_id=student_id, name=ctx.name, grade_level=ctx.grade_level,
        language=ctx.language, weak_topics=ctx.weak_topics, strong_topics=ctx.strong_topics,
        recent_topics=ctx.recent_topics, total_sessions=total_sessions,
        total_quiz_correct=sum(1 for q in quiz_rows if q.correct),
        total_quiz_attempted=len(quiz_rows),
    )


@app.patch("/student/{student_id}")
async def update_student(student_id: str, req: CreateStudentRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Student).where(Student.id == student_id))
    student = result.scalar_one_or_none()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    student.name = req.name
    student.grade_level = req.grade_level
    student.language = req.language
    await db.flush()
    return {"status": "updated"}


@app.get("/student/{student_id}/sessions")
async def get_student_sessions(student_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(DBSession).where(DBSession.student_id == student_id).order_by(DBSession.created_at.desc())
    )
    sessions = result.scalars().all()
    out = []
    for s in sessions:
        msg_result = await db.execute(
            select(Message)
            .where(Message.session_id == s.id, Message.role == "student")
            .order_by(Message.created_at.asc())
            .limit(1)
        )
        first_msg = msg_result.scalar_one_or_none()
        out.append({
            "id": s.id,
            "summary": s.summary or "New Conversation",
            "first_query": first_msg.content if first_msg else "General Tutoring",
            "created_at": s.created_at.isoformat(),
            "ended_at": s.ended_at.isoformat() if s.ended_at else None,
        })
    return out


@app.delete("/session/{session_id}")
async def delete_session(session_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(DBSession).where(DBSession.id == session_id))
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    from sqlalchemy import delete
    from db.models import QuizResult
    await db.execute(delete(Message).where(Message.session_id == session_id))
    await db.execute(delete(QuizResult).where(QuizResult.session_id == session_id))
    await db.delete(session)
    await db.commit()
    return {"status": "deleted"}


# ── Session Endpoints ─────────────────────────────────────────────────────────

@app.post("/session", response_model=SessionResponse)
async def create_session(req: CreateSessionRequest, db: AsyncSession = Depends(get_db)):
    session = DBSession(id=str(uuid.uuid4()), student_id=req.student_id)
    db.add(session)
    await db.flush()
    return SessionResponse(
        session_id=session.id,
        student_id=session.student_id,
        created_at=session.created_at.isoformat(),
    )


@app.get("/session/{session_id}/history")
async def get_history(session_id: str, db: AsyncSession = Depends(get_db)):
    history = await get_session_history(session_id, db)
    return {"session_id": session_id, "messages": history}


@app.post("/session/end")
async def end_session(req: EndSessionRequest, db: AsyncSession = Depends(get_db)):
    from openai import AsyncOpenAI
    result = await db.execute(select(DBSession).where(DBSession.id == req.session_id))
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    history = await get_session_history(req.session_id, db, limit=30)
    if history:
        messages_text = "\n".join([f"{m['role'].upper()}: {m['content'][:100]}" for m in history])
        try:
            oai = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
            resp = await oai.chat.completions.create(
                model="gpt-4o",
                messages=[{"role": "user", "content": f"Summarize this tutoring session in 2-3 sentences:\n{messages_text}"}],
                max_tokens=120,
            )
            session.summary = resp.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"Session summary error: {e}")
    session.ended_at = datetime.utcnow()
    await db.flush()
    return {"status": "ended", "summary": session.summary}


# ── Chat Endpoint ─────────────────────────────────────────────────────────────

@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest, db: AsyncSession = Depends(get_db)):
    ctx = await load_student_context(req.student_id, db)
    history = await get_session_history(req.session_id, db, limit=20)
    rag_context = ""
    await save_message(req.session_id, "student", req.message, db=db)
    result = await run_orchestrator(
        student_input=req.message,
        student_context=ctx.model_dump(),
        conversation_history=history,
        session_id=req.session_id,
        pending_quiz_question=req.pending_quiz_question or "",
        rag_context=rag_context,
    )
    final_response = result.get("final_response", "I'm here to help! What would you like to learn?")
    topic = result.get("topic", "")
    intent = result.get("intent", "")
    await save_message(
        req.session_id, "assistant", final_response,
        intent=intent, emotion=result.get("emotion", ""), db=db
    )
    if topic and intent == "explain":
        await update_topic_score(req.student_id, topic, result.get("subject", "science"), 0.05, db)
    if intent == "check_answer":
        eval_data = result.get("quiz_answer_eval", {})
        if eval_data and req.pending_quiz_question:
            score_delta = 0.1 if eval_data.get("correct") else -0.05
            if topic:
                await update_topic_score(req.student_id, topic, result.get("subject", "science"), score_delta, db)
            await save_quiz_result(
                student_id=req.student_id, session_id=req.session_id,
                topic=topic or "unknown", question=req.pending_quiz_question,
                answer=req.message, correct=eval_data.get("correct", False),
                feedback=eval_data.get("feedback", ""), db=db,
            )
    return ChatResponse(
        response=final_response, intent=intent, topic=topic,
        emotion=result.get("emotion", "neutral"),
        confusion_detected=result.get("confusion_detected", False),
        quiz_question=result.get("quiz_question", ""),
        session_id=req.session_id,
    )


# ── TTS Endpoint ──────────────────────────────────────────────────────────────

@app.post("/tts")
async def text_to_speech(payload: dict):
    from fastapi.responses import Response
    text = payload.get("text", "")
    if not text:
        raise HTTPException(status_code=400, detail="text is required")
    tts = get_tts()
    audio_bytes = await tts.synthesize_bytes(text)
    return Response(content=audio_bytes, media_type="audio/mpeg")


# ── Voice WebSocket ───────────────────────────────────────────────────────────

@app.websocket("/voice/stream")
async def voice_stream(websocket: WebSocket):
    """
    Full-duplex voice WebSocket.

    Client → Server:
      1. JSON { type: "config", session_id, student_id }
      2. Binary PCM16 @ 16kHz (continuously)
      3. JSON { type: "interrupt" }
      4. JSON { type: "ping" }

    Server → Client:
      • JSON { type: "ready", stt: "deepgram" }
      • JSON { type: "transcript_partial", text }
      • JSON { type: "transcript_final", text }
      • JSON { type: "tts_sentence", sentence_index, text }
      • Binary MP3 chunks (Aria speaking)
      • JSON { type: "tts_done" }
      • JSON { type: "whiteboard", script: {...} }
      • JSON { type: "response", text, intent, topic, emotion, quiz_question }
      • JSON { type: "interrupted" }
      • JSON { type: "pong" }
      • JSON { type: "error", message }
    """
    await websocket.accept()
    logger.info("Voice WebSocket connected")

    tts = get_tts()
    tts.reset()

    session_id: str = ""
    student_id: str = ""
    pending_quiz: str = ""
    last_partial_response: str = ""
    last_explanation_question: str = ""

    voice_stt = None  # DeepgramSTT or SarvamSTT

    # Debounce final transcript: wait 3 sec of silence before treating as one question (avoids split on short pauses)
    _transcript_buffer: list[str] = []
    _final_timer_task: Optional[asyncio.Task] = None

    db: Optional[AsyncSession] = None
    db_gen = get_db()
    try:
        db = await db_gen.__anext__()
    except Exception as e:
        logger.warning(f"DB unavailable for voice stream (using demo context): {e}")

    # ── Helpers ───────────────────────────────────────────────────────────────

    async def send_json(data: dict):
        try:
            await websocket.send_text(json.dumps(data))
        except Exception:
            pass

    async def send_bytes_safe(data: bytes):
        try:
            await websocket.send_bytes(data)
        except Exception:
            pass

    # ── Pipeline lock: only one AI+TTS pipeline at a time ────────────────────
    _pipeline_lock = asyncio.Lock()

    async def send_welcome_greeting():
        """Send a welcome message with the student's name as TTS right after call starts."""
        async with _pipeline_lock:
            try:
                name = "there"
                if db is not None and student_id:
                    try:
                        ctx = await load_student_context(student_id, db)
                        if ctx and getattr(ctx, "name", None):
                            name = (ctx.name or "there").strip() or "there"
                    except Exception:
                        pass
                greeting = f"Hi {name}, welcome! Which language would you like to use for our conversation — English, Hindi, Telugu, or any other language? Just say the language name."
                await send_json({"type": "tts_sentence", "sentence_index": 0, "text": greeting})
                async for audio_chunk in tts.synthesize_stream(greeting):
                    if tts._interrupted:
                        break
                    await send_bytes_safe(audio_chunk)
                await send_json({"type": "tts_done"})
            except Exception as e:
                logger.warning(f"Welcome greeting failed: {e}")

    async def handle_final_transcript(text: str):
        """
        Called when STT fires speech_final.
        Runs: student text → AI stream → TTS per sentence → whiteboard emit.
        """
        nonlocal pending_quiz, last_partial_response, last_explanation_question

        text = text.strip()
        if not text:
            return

        logger.info(f"Utterance: {text!r}")
        await send_json({"type": "transcript_final", "text": text})

        # Stop any currently playing TTS immediately
        tts.interrupt()

        async with _pipeline_lock:
            tts.reset()  # clear interrupted flag for this new response

            try:
                if db is not None:
                    ctx = await load_student_context(student_id or "demo", db)
                    history = await get_session_history(session_id, db, limit=10)
                    if session_id:
                        await save_message(session_id, "student", text, db=db)
                else:
                    ctx = StudentContext(student_id=student_id or "demo")
                    history = []
                rag_context = ""

                # If student interrupted our previous explanation, pass context so Aria
                # answers the interruption then continues the main topic (no "Hi there" restart).
                interruption_context = None
                if last_partial_response and last_explanation_question:
                    interruption_context = {
                        "partial_response": last_partial_response,
                        "question_being_answered": last_explanation_question,
                    }
                    last_partial_response = ""
                    last_explanation_question = ""

                full_response = []
                sentence_index = 0
                response_language = "en"  # set from __METADATA__ when received
                stored_meta = None  # defer response + save until after all sentences (for teaching plan)

                async for chunk in run_orchestrator_stream(
                    student_input=text,
                    student_context=ctx.model_dump(),
                    conversation_history=history,
                    session_id=session_id,
                    pending_quiz_question=pending_quiz,
                    rag_context=rag_context,
                    interruption_context=interruption_context,
                ):
                    if chunk.startswith("__METADATA__:"):
                        try:
                            meta = chunk.replace("__METADATA__:", "")
                            parts = meta.split("|")
                            topic = parts[0] if len(parts) > 0 else ""
                            intent = parts[1] if len(parts) > 1 else "explain"
                            emotion = parts[2] if len(parts) > 2 else "neutral"
                            quiz_q = parts[3] if len(parts) > 3 else ""
                            response_language = parts[4].strip().lower() if len(parts) > 4 else "en"
                            pending_quiz = quiz_q
                            stored_meta = {"topic": topic, "intent": intent, "emotion": emotion, "quiz_question": quiz_q}
                            # Defer response JSON and save until tts_done so full_response is complete (teaching plan sends metadata first)
                        except Exception as e:
                            logger.error(f"Metadata parse error: {e}")

                    elif chunk.startswith("__WHITEBOARD__:"):
                        try:
                            wb_json_str = chunk.replace("__WHITEBOARD__:", "")
                            wb_script = json.loads(wb_json_str)
                            await send_json({"type": "whiteboard", "script": wb_script})
                            logger.info(f"Whiteboard emitted: {wb_script.get('topic')!r}")
                        except Exception as e:
                            logger.warning(f"Whiteboard emit error: {e}")

                    else:
                        # Plain sentence → tag with index, then TTS
                        if not chunk.strip():
                            continue

                        full_response.append(chunk)

                        # Tell frontend which sentence is about to play
                        # so it can advance the whiteboard step
                        await send_json({
                            "type": "tts_sentence",
                            "sentence_index": sentence_index,
                            "text": chunk,
                        })

                        # Stream TTS audio chunk by chunk (use response language for correct voice)
                        async for audio_chunk in tts.synthesize_stream(chunk, language=response_language):
                            if tts._interrupted:
                                break
                            await send_bytes_safe(audio_chunk)

                        # After this sentence's audio is sent, tell frontend to show this step (line-by-line like a marker)
                        await send_json({"type": "tts_sentence_end", "sentence_index": sentence_index})
                        sentence_index += 1

                        # Stop processing remaining sentences if interrupted
                        if tts._interrupted:
                            logger.info("TTS interrupted — stopping pipeline")
                            # Remember what we had said and what we were explaining, so next
                            # turn Aria can answer the interruption then continue the topic.
                            if full_response and text:
                                last_partial_response = " ".join(full_response)
                                last_explanation_question = text
                            break

                # Now full_response is complete; send response and save (teaching plan sends metadata before sentences)
                if stored_meta is not None:
                    if session_id and db is not None:
                        await save_message(
                            session_id, "assistant", " ".join(full_response),
                            intent=stored_meta["intent"], emotion=stored_meta["emotion"], db=db
                        )
                    await send_json({
                        "type": "response",
                        "text": " ".join(full_response),
                        "intent": stored_meta["intent"],
                        "topic": stored_meta["topic"],
                        "emotion": stored_meta["emotion"],
                        "quiz_question": stored_meta["quiz_question"],
                    })
                await send_json({"type": "tts_done"})

            except Exception as e:
                logger.error(f"handle_final_transcript error: {e}", exc_info=True)
                error_speech = "Sorry, I ran into a small problem there. Could you ask me again?"
                async for audio_chunk in tts.synthesize_stream(error_speech, language=response_language):
                    await send_bytes_safe(audio_chunk)
                await send_json({"type": "tts_done"})

    # ── STT callback: debounce final transcript by 3 seconds ─────────────────────

    async def _on_final_after_silence():
        """After 3 sec with no new final transcript, merge buffer and process as one question."""
        nonlocal _final_timer_task
        try:
            await asyncio.sleep(3.0)
        except asyncio.CancelledError:
            return
        finally:
            _final_timer_task = None
        if not _transcript_buffer:
            return
        merged = " ".join(_transcript_buffer).strip()
        _transcript_buffer.clear()
        if merged:
            await handle_final_transcript(merged)

    def on_transcript(text: str, is_final: bool):
        nonlocal _final_timer_task
        if is_final:
            text = (text or "").strip()
            if text:
                _transcript_buffer.append(text)
            if _final_timer_task is not None and not _final_timer_task.done():
                _final_timer_task.cancel()
            _final_timer_task = asyncio.create_task(_on_final_after_silence())
        else:
            asyncio.create_task(send_json({"type": "transcript_partial", "text": text}))

    # ── Main receive loop ─────────────────────────────────────────────────────

    try:
        while True:
            message = await websocket.receive()

            if "text" in message:
                try:
                    data = json.loads(message["text"])
                except json.JSONDecodeError:
                    continue

                msg_type = data.get("type", "")

                if msg_type == "config":
                    session_id = data.get("session_id", "")
                    student_id = data.get("student_id", "")
                    logger.info(f"Config: session={session_id} student={student_id}")
                    try:
                        from config import settings as cfg
                        if getattr(cfg, "USE_SARVAM_VOICE_ONLY", False) and getattr(cfg, "SARVAM_API_KEY", None) and cfg.SARVAM_API_KEY.strip():
                            from voice.sarvam_stt import SarvamSTT
                            voice_stt = SarvamSTT(on_transcript=on_transcript)
                            await voice_stt.start()
                            stt_name = "sarvam"
                        else:
                            from voice.stt import DeepgramSTT
                            voice_stt = DeepgramSTT(on_transcript=on_transcript)
                            await voice_stt.start()
                            stt_name = "deepgram"
                        # Greet student by name first; then send ready so they see "listening" after the welcome
                        await send_welcome_greeting()
                        await send_json({"type": "ready", "stt": stt_name})
                    except Exception as e:
                        logger.error(f"Voice STT start failed: {e}")
                        await send_json({
                            "type": "error",
                            "message": f"Could not start speech service: {e}. Check API keys in .env (DEEPGRAM_API_KEY or SARVAM_API_KEY + USE_SARVAM_VOICE_ONLY)"
                        })
                        await websocket.close(code=1011)
                        return

                elif msg_type == "interrupt":
                    tts.interrupt()
                    await send_json({"type": "interrupted"})
                    logger.info("TTS interrupted by student")

                elif msg_type == "ping":
                    await send_json({"type": "pong"})

            elif "bytes" in message:
                if voice_stt:
                    await voice_stt.send_audio(message["bytes"])

    except WebSocketDisconnect:
        logger.info("Voice WebSocket disconnected cleanly")
    except RuntimeError as e:
        if "disconnect" in str(e).lower() or "receive" in str(e).lower():
            logger.info("Voice WebSocket closed by client")
        else:
            logger.error(f"Voice WebSocket runtime error: {e}", exc_info=True)
    except Exception as e:
        logger.error(f"Voice WebSocket error: {e}", exc_info=True)
    finally:
        tts.interrupt()
        if voice_stt:
            try:
                await voice_stt.stop()
            except Exception:
                pass
        try:
            await db_gen.aclose()
        except Exception:
            pass
        logger.info("Voice WebSocket cleaned up")


# ── Health Check ──────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "AI Teacher Assistant",
        "version": "1.0.0",
        "openai": bool(settings.OPENAI_API_KEY),
        "deepgram": bool(settings.DEEPGRAM_API_KEY),
        "pinecone": bool(settings.PINECONE_API_KEY),
    }