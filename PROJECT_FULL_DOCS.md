# AI Teacher Assistant — Project Documentation

## 🌟 Executive Summary
The **AI Teacher Assistant** (codenamed **Aria**) is a sophisticated, full-stack Proof of Concept (POC) designed to demonstrate the power of multi-agent AI in education. Unlike a standard chatbot, Aria acts as a human-like tutor that structures explanations, detects student confusion, adapts to academic levels, and uses real-time voice interaction to create an immersive learning experience.

---

## 🛠️ Technology Stack

### **Frontend**
- **Framework**: [Next.js 14+](https://nextjs.org/) (App Router)
- **Language**: TypeScript
- **Styling**: Tailwind CSS
- **Voice/Audio**: WebRTC, Web Audio API, and WebSocket for real-time streaming
- **State Management**: React Hooks & Context API

### **Backend**
- **Framework**: [FastAPI](https://fastapi.tiangolo.com/) (Python 3.11+)
- **Brain/Orchestration**: [LangGraph](https://python.langchain.com/docs/langgraph) for complex multi-agent workflows
- **LLM**: OpenAI GPT models
- **Database**: PostgreSQL with SQLAlchemy (Async)
- **RAG/Memory**: Pinecone (Vector Database) for long-term document retrieval
- **Voice STT**: Deepgram (Real-time WebSocket) with OpenAI Whisper fallback
- **Voice TTS**: OpenAI TTS (Streaming)

### **Infrastructure**
- **Containerization**: Docker & Docker Compose
- **Testing**: Pytest for backend logic and API integration

---

## 🏗️ System Architecture

### **Data Flow**
1. **Input**: Student provides input via Text or Voice (WebSocket).
2. **STT**: If voice, the audio is streamed to Deepgram or Whisper for transcription.
3. **Orchestration**: The text is sent to the **LangGraph Orchestrator**.
4. **Agents**: Multiple specialized agents process the request:
   - **Intent Agent**: Categorizes the student's request (Explaining, Quiz, etc.).
   - **Level Agent**: Determines the student's academic level (Elementary to College).
   - **Teacher Agent**: Generates a structured explanation (Definition → Analogy → Example → Takeaway).
   - **Confusion Agent**: Detects if the student is struggling or frustrated.
   - **Simplifier Agent**: Rewrites complex parts using simpler analogies if confusion is detected.
   - **Quiz Agent**: Generates and evaluates interactive questions.
   - **Memory Agent**: Reads/Writes student history and mastery scores to the DB.
5. **Output**: The logic is assembled and sent back to the client.
6. **TTS**: The text response is streamed as audio to the browser for immediate playback.

---

## 📁 Project Structure Deep Dive

### **Root Directory**
- `README.md`: High-level overview and quick start guide.
- `docker-compose.yml`: Defines the multi-container setup (Frontend, Backend, DB).
- `.gitignore`: Standard exclusions for Python/Node/Next.js.

### **Backend (`/backend`)**
- `main.py`: The heart of the API. Contains endpoints for Auth, Student Management, Sessions, Chat, and Voice WebSockets.
- `config.py`: Environment variable management and settings.
- `requirements.txt`: Python package dependencies.
- **`/agents`**:
  - `orchestrator.py`: Defines the LangGraph state machine that coordinates all agents.
  - `teacher_agent.py`: Implements the core pedagogical logic.
  - `intent_agent.py`: Natural language classification of the message.
  - `level_agent.py`: Vocabulary and concept complexity analysis.
  - `quiz_agent.py`: Logic for testing student knowledge.
  - `memory_agent.py`: Integration with the database for long-term student data.
- **`/rag`**:
  - `retriever.py`: Logic for searching the science knowledge base.
  - `indexer.py`: Script to populate vector indexes (Pinecone).
- **`/voice`**:
  - `stt.py`: Handles incoming audio streams and converts them to text.
  - `tts.py`: Converts text responses into high-quality audio streams.
- **`/db`**:
  - `models.py`: Database tables for Students, Sessions, Messages, and Mastery.
  - `database.py`: Async connection setup for PostgreSQL.

### **Frontend (`/frontend`)**
- `package.json`: Frontend dependencies and scripts.
- **`/src/app`**:
  - `page.tsx`: The main Chat/Tutor interface.
  - `layout.tsx`: Root layout with font and metadata configuration.
- **`/src/components`**:
  - `VoiceMode.tsx`: High-performance duplex voice UI.
  - `StudentSetup.tsx`: The onboarding interface for setting up a profile.
  - `StudentProfilePanel.tsx`: Sidebar showing progress, mastery across topics, and weak areas.
  - `MessageBubble.tsx`: Styled chat bubbles supporting markdown and specialized formatting.
  - `SessionReport.tsx`: Detailed summary shown when a session ends.
- **`/src/hooks`**:
  - `useVoice.ts`: Manages WebSocket connections for voice and audio state.
  - `useChat.ts`: Orchestrates message history and API calls.

---

## 💾 Database Schema
Using PostgreSQL, we track:
- **`students`**: Basic info, authentication, language, and current grade level.
- **`student_topics`**: Tracking "Mastery Score" (0-100) per science topic (e.g., Photosynthesis, Atomic Structure).
- **`sessions`**: Aggregate data for each tutoring session (start time, summary).
- **`messages`**: Full audit trail of every message exchanged, categorized by role (user/assistant).
- **`quiz_results`**: Detailed log of every quiz question answered by the student.

---

## 🚀 Key Features of "Aria"
1. **Full-Duplex Voice**: Low-latency interaction where you can speak mid-response to interrupt the AI.
2. **Pedagogical Structure**: Aria doesn't just "talk"; she follows a proven teaching structure:
   - **Definition**: Clear, concise statement.
   - **Analogy**: Relatable comparison to real-world concepts.
   - **Example**: Concrete scenarios to solidify the idea.
   - **Takeaway**: The essential point to remember.
3. **Adaptive Simplification**: If the AI detects "I don't get it" or frustration, it automatically switches to a simpler explanation level with different analogies.
4. **Learning Analytics**: The system uses mastery scores to identify "Weak Topics" and proactively revisits them.
5. **Multi-Agent Persistence**: Using LangGraph, the AI maintains a "Learning State" that survives across multiple messages within a session.

---

## 🧪 Testing and Quality
- **Unit Tests**: Coverage for individual agent logic in `tests/test_agents.py`.
- **Integration Tests**: End-to-end API flow testing in `tests/test_api.py`.
- **Manual Checklist**: includes voice interruption tests, off-topic detection, and level-adaptation verification.

---

## 🛠️ Roadmap & Future Enhancements
- [ ] **Visual Aids**: Integrating DALL-E 3 or stable diffusion to generate diagrams on the fly.
- [ ] **Multi-Student Classrooms**: Collaborative sessions where multiple students can learn together.
- [ ] **Mobile App**: Native iOS/Android versions using React Native or Flutter.
- [ ] **Advanced RAG**: Moving beyond PDFs to supporting interactive web-search for latest scientific discoveries.
