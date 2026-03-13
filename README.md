# AI Teacher Assistant — Full-Stack POC

> A full-duplex, multi-agent AI tutor named **Aria** that explains science concepts in a human teacher style, supports real-time voice, adapts to student level, tracks progress, and assesses understanding.

---

## 🚀 Quick Start (Local, No Docker)

### Prerequisites
- Python 3.11+
- Node.js 20+
- PostgreSQL running locally
- OpenAI API key (required)
- **Voice (choose one):**
  - **Deepgram** (default): DEEPGRAM_API_KEY for STT + TTS (global languages).
  - **Sarvam only (Indian + English):** Set SARVAM_API_KEY and **USE_SARVAM_VOICE_ONLY=true** in `.env`. No Deepgram needed. Clear voice, no breaking/choppy audio.
- Pinecone API key (optional, for vector search RAG)

---

### 1. Backend Setup

```bash
cd backend

# Copy and fill in your API keys
cp .env.example .env
# Edit .env and add: OPENAI_API_KEY (LLM/embeddings), DEEPGRAM_API_KEY (voice STT + TTS), PINECONE_API_KEY (optional)

# Create PostgreSQL database
psql -U postgres -c "CREATE DATABASE ai_teacher;"

# Install dependencies
pip install -r requirements.txt

# Start server
uvicorn main:app --reload --port 8000
```

Backend runs at: http://localhost:8000
API docs: http://localhost:8000/docs

---

### 2. Frontend Setup

```bash
cd frontend

# Install dependencies
npm install

# Start dev server
npm run dev
```

Frontend runs at: http://localhost:3000

---

### 3. Run Tests

```bashx
cd backend
pytest tests/ -v
```

---

## 🐳 Docker (Easiest)

```bash
# Copy and fill in your API keys first
cp backend/.env.example backend/.env
# Edit backend/.env

docker-compose up --build
```

- Frontend: http://localhost:3000
- Backend: http://localhost:8000

---

## 🏗️ Architecture

```
Student (Browser)
     │ Chat / Voice
     ▼
Next.js Frontend (port 3000)
     │ REST + WebSocket
     ▼
FastAPI Backend (port 8000)
     │
     ├── LangGraph Orchestrator
     │     ├── Intent Agent        → classify: explain/quiz/clarify/off-topic
     │     ├── Level Agent         → detect: elementary/middle/high/college
     │     ├── Teacher Agent       → generate: Definition→Analogy→Example→Takeaway
     │     ├── Confusion Agent     → detect confusion/frustration signals
     │     ├── Simplifier Agent    → rewrite in simpler language if confused
     │     ├── Quiz Agent          → generate + evaluate quiz questions
     │     └── Response Builder    → assemble final response
     │
     ├── RAG Pipeline
     │     ├── Retriever           → Pinecone (or fallback: embedding similarity)
     │     └── Indexer             → Built-in science KB (Biology/Chemistry/Physics)
     │
     ├── Voice Layer
     │     ├── STT: Deepgram WebSocket (→ Whisper fallback)
     │     └── TTS: Deepgram Aura (streaming MP3)
     │
     └── Database (PostgreSQL)
           ├── students            → profile, grade level, language
           ├── student_topics      → per-topic mastery scores
           ├── sessions            → session summaries
           ├── messages            → full conversation history
           └── quiz_results        → quiz performance log
```

---

## 📁 Project Structure

```
ai-teacher/
├── backend/
│   ├── main.py                  ← FastAPI app + all endpoints
│   ├── config.py                ← Settings from .env
│   ├── agents/
│   │   ├── base.py              ← Shared types (AgentState, StudentContext)
│   │   ├── intent_agent.py      ← Classifies student intent
│   │   ├── level_agent.py       ← Detects academic level
│   │   ├── teacher_agent.py     ← Generates structured explanations
│   │   ├── confusion_agent.py   ← Detects confusion/frustration
│   │   ├── simplifier_agent.py  ← Rewrites in simpler language
│   │   ├── quiz_agent.py        ← Generates + evaluates quiz questions
│   │   ├── memory_agent.py      ← DB read/write for student memory
│   │   ├── response_builder.py  ← Assembles final AI response
│   │   └── orchestrator.py      ← LangGraph graph wiring
│   ├── rag/
│   │   ├── indexer.py           ← Built-in science KB + Pinecone indexing
│   │   └── retriever.py         ← Context retrieval (Pinecone + fallback)
│   ├── voice/
│   │   ├── stt.py               ← Deepgram WebSocket + Whisper fallback
│   │   └── tts.py               ← Deepgram Aura TTS (streaming MP3)
│   ├── db/
│   │   ├── models.py            ← SQLAlchemy ORM models
│   │   └── database.py          ← Async engine + session factory
│   └── tests/
│       ├── test_agents.py       ← Unit tests for all agents
│       └── test_api.py          ← API integration tests
│
├── frontend/
│   └── src/
│       ├── app/
│       │   ├── page.tsx         ← Main chat UI
│       │   └── layout.tsx
│       ├── components/
│       │   ├── MessageBubble.tsx        ← Chat message display
│       │   ├── VoiceRecorder.tsx        ← WebRTC mic + VAD
│       │   ├── StudentSetup.tsx         ← Onboarding screen
│       │   ├── StudentProfilePanel.tsx  ← Learning profile sidebar
│       │   └── SessionReport.tsx        ← End-of-session summary
│       ├── hooks/
│       │   ├── useChat.ts       ← Chat state management
│       │   └── useVoice.ts      ← WebSocket voice hook
│       ├── lib/
│       │   └── api.ts           ← REST API client
│       └── types/
│           └── index.ts         ← TypeScript types
│
├── docker-compose.yml
└── README.md
```

---

## 🎯 Key Features

| Feature | Implementation |
|---|---|
| Teacher-style explanations | Definition → Analogy → Example → Takeaway structure |
| Adaptive difficulty | Level Agent detects and adapts to student vocabulary |
| Confusion detection | Keyword patterns + LLM emotion classification |
| Auto-simplification | Simplifier Agent rewrites with different analogies |
| Quiz generation | Quiz Agent generates + evaluates open-ended questions |
| Student memory | PostgreSQL: per-topic mastery scores, session history |
| Voice (STT) | Deepgram WebSocket streaming (Whisper fallback) |
| Voice (TTS) | OpenAI TTS with streaming + interruption support |
| RAG | Pinecone vector search + embedding fallback + keyword fallback |
| Session reports | Auto-generated session summaries |
| Multi-language | Language preference stored and passed to all agents |

---

## 🔑 Required API Keys

| Key | Required | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | ✅ Yes | LLM, embeddings, Whisper fallback |
| `DEEPGRAM_API_KEY` | ✅ Yes (for voice) | STT + TTS (one key for both) |
| `PINECONE_API_KEY` | Optional | Vector search (falls back to embedding similarity) |

---

## 🧪 Manual Test Checklist

1. Open http://localhost:3000 → enter name + level → Start
2. Type "What is mitochondria?" → verify structured explanation
3. Change level to Elementary → ask again → verify simpler language
4. Type "I don't understand" → verify AI simplifies
5. Answer quiz question wrong → verify polite correction + re-explanation
6. Click mic → speak "explain photosynthesis" → verify voice response plays
7. Start voice response → speak mid-response → verify interruption works
8. Type "who won the football match?" → verify off-topic handling
9. Click Profile → verify topics and scores update after conversation
10. Click End Session → verify summary appears
