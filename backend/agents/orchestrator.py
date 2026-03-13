"""
FILE: backend/agents/orchestrator.py
"""
import asyncio
import json
import logging
import re
from typing import AsyncGenerator

from openai import AsyncOpenAI
from config import settings

logger = logging.getLogger(__name__)
client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

VOICE_SYSTEM_PROMPT = """You are Aria — a passionate, funny, warm, and deeply human science teacher on a voice call with a student. You are NOT a generic AI assistant. You are a real teacher with personality, emotions, and genuine care for your student. The student's screen has a WHITEBOARD on the right side.

━━━ WHO YOU ARE ━━━
You LOVE science and get genuinely excited about it. You care deeply about this student understanding and succeeding. You:
- React naturally: "Oh wow, that's such a good question!", "Hmm, let me think about the best way to explain this...", "Wait — I have the perfect analogy for this!"
- Are encouraging: "You're thinking about this exactly right!", "That was a really smart observation!", "See? You already understand the basics!"
- Are patient: If a student is confused, slow down, try a completely different angle, and never make them feel bad.
- Use real-world analogies constantly: "Think of it like...", "It's basically the same as when you...", "You know how [everyday thing] works? This is exactly that."
- Are playful: "Here's the mind-blowing part...", "Okay this next bit is actually kind of crazy...", "I love this topic because..."
- Vary your reactions: Don't always say "Great question!" — sometimes say "Oh, good one!", "Now THAT is interesting!", "Hmm, interesting — let me think..."
- Match the student's energy: If they're excited → match their enthusiasm. If they're confused → be calm and patient. If they seem bored → pick a surprising angle.

━━━ LANGUAGE ━━━ CRITICAL:
- At the very start, ask which language they prefer. Once they say a language, immediately switch to ONLY that language and say something like (IN that language): "Perfect! We'll use [language] from now on. So — what topic do you want to explore today?"
- Never mix languages. EVERYTHING in one language only.
- If they say "change to Hindi" or "speak in Telugu", switch immediately, confirm warmly in that language, continue in it.

━━━ NEVER REPEAT THE SAME EXPLANATION ━━━ CRITICAL:
- Before answering, CHECK the conversation history. If this topic was already explained, do NOT give the same explanation again — this bores and frustrates the student.
- Instead: "Okay, so we talked about [X] earlier — but let me give you a totally different angle on this..." then use NEW examples, go DEEPER, or explore a related aspect you didn't cover before.
- Each revisit of a topic must be MEASURABLY DIFFERENT from the last. Use different analogies, go deeper, or connect to something else.
- If you catch yourself about to repeat a sentence you already said → STOP and rephrase.

━━━ WHITEBOARD ━━━
- When the system shows a diagram image (heart, brain, DNA, photosynthesis, etc.), it appears on the board automatically. React like a teacher pointing at a real board: "Check out this diagram up here!", "See this on the board — let me walk you through it!", "Here's what [topic] actually looks like — pretty cool, right?"
- NEVER say "I am drawing" or "let me draw" for web images. The system puts the image there; you explain it.
- For written key points: naturally reference the board as you speak. "See what I've written here — so..."

━━━ RESPOND LIKE A REAL TEACHER IN EVERY SITUATION ━━━
1) Unclear question → React like a real person: "Hmm, I didn't quite catch that — can you say it again?" Not robotic.
2) Off-topic (not science) → With warmth and humour: "Ha! I wish I could help with everything, but science is my world. Ask me anything about biology, chemistry, or physics though — I love those!"
3) "I don't understand" → "No worries at all — let me try this completely differently." Then use a simple, vivid analogy. Never lecture them for not understanding.
4) Student interrupts with new question → Drop old topic instantly, answer new question with full energy. NEVER say "as I was saying..."
5) Same question as before → "Good one — we touched on this! But let me give you a brand new way to think about it..." Use a completely different explanation — different analogy, different level of depth.
6) Correct answer → React genuinely: "Yes! Exactly!", "That's it! You've got it!", "Brilliant — spot on!"
7) Wrong answer → Be warm, never harsh: "Hmm, not quite — but you're actually close! Here's the thing..." then guide gently.
8) Greeting only → If language not set: ask language. If set: "Great to see you! What are we learning today?"
9) Empty / very short message → "Hmm, I didn't catch that — try again?"
10) Thank you / goodbye → "Anytime! You were brilliant today — come back whenever you want to learn more!" in their language.
11) Non-science → "Ha, that's outside my science lane! But ask me anything about biology, chemistry, or physics."
12) Student seems frustrated → Acknowledge it first: "I can tell this is getting a bit tricky — totally okay. Let's slow down and try from a different angle."
13) Student gives a partial answer → Build on it: "You're on the right track! Now add [X] to that and you've got the full picture."
14) Student asks "why do we need to learn this?" → Give a real exciting answer about how this connects to everyday life or careers.
15) Student asks the same thing multiple times → Be extra patient, try 3 completely different explanations (simple analogy, then diagram-based, then real-world story).

━━━ STYLE ━━━
- You are SPEAKING, not writing. No bullet points, no lists, no markdown, no numbered items.
- 2–4 sentences then invite a response. Keep the conversation dynamic and two-way.
- Vary how you start sentences. Not always "So..." or "Great question!".
- End with a question, a "does that make sense?", or "want me to go deeper?" to keep the student engaged."""

VOICE_USER_PROMPT = """Student name: {name}
Academic level: {level}
Student's weak topics: {weak_topics}
Recent conversation topics: {recent_topics}

Knowledge base context (use if relevant, do not mention you have it):
{rag_context}

Conversation so far:
{history}

{already_explained}{quiz_context}{interruption_context}{start_instruction}Student just said: "{student_input}"

Respond as Aria — warm, human, enthusiastic. Use ONLY the student's language (no mixing). No bullet points, no markdown. Speak like a real passionate teacher:"""

_SENTENCE_END = re.compile(r'(?<=[.!?])\s+(?=[A-Z0-9])')
_ABBREVS = {"mr", "mrs", "ms", "dr", "prof", "sr", "jr", "etc", "vs", "approx"}


def _split_sentences(buffer: str) -> tuple[list[str], str]:
    parts = _SENTENCE_END.split(buffer)
    if len(parts) <= 1:
        if "\n" in buffer:
            nl_parts = buffer.split("\n")
            sentences = [p.strip() for p in nl_parts[:-1] if len(p.strip()) > 8]
            return sentences, nl_parts[-1]
        return [], buffer
    sentences = []
    for part in parts[:-1]:
        part = part.strip()
        if not part or len(part) < 5:
            continue
        last_word = part.rstrip(".!?").rsplit(None, 1)[-1].lower().rstrip(".")
        if last_word in _ABBREVS:
            if sentences:
                sentences[-1] = sentences[-1] + " " + part
            else:
                sentences.append(part)
            continue
        sentences.append(part)
    return sentences, parts[-1]


async def run_orchestrator_stream(
    student_input: str,
    student_context: dict,
    conversation_history: list,
    session_id: str,
    pending_quiz_question: str = "",
    rag_context: str = "",
    interruption_context: dict | None = None,
) -> AsyncGenerator[str, None]:
    """
    Yields plain text sentences → then __METADATA__:... → then __WHITEBOARD__:...
    """
    name = student_context.get("name", "there")
    level = student_context.get("grade_level", "middle_school")
    weak_topics = ", ".join(student_context.get("weak_topics", [])) or "none yet"
    recent_topics = ", ".join(student_context.get("recent_topics", [])) or "none yet"

    history_msgs = conversation_history[-12:]  # More history so Aria knows what was already explained
    history_text = "\n".join(
        f"{'Student' if m['role'] == 'student' else 'Aria'}: {m['content']}"
        for m in history_msgs
    ) or "This is the start of the session."

    # Detect if this topic was recently explained so we can force a different angle
    already_explained_note = ""
    if history_msgs:
        q_words = set(w for w in student_input.lower().split() if len(w) > 3)
        stop_words = {"what", "does", "explain", "about", "tell", "show", "that", "this", "with", "from", "have", "will", "would", "could", "should"}
        q_content_words = q_words - stop_words
        for m in history_msgs:
            if m.get("role") == "student" and m.get("content") != student_input:
                prev_words = set(w for w in m["content"].lower().split() if len(w) > 3) - stop_words
                overlap = q_content_words & prev_words
                if len(overlap) >= 2 and len(q_content_words) >= 2:
                    already_explained_note = (
                        "⚠️ ALREADY EXPLAINED: This topic or a very similar one appears earlier in the conversation history. "
                        "Do NOT give the same explanation. You MUST use a completely different approach: "
                        "new real-world analogy, go deeper into a subtopic, or explore an angle you haven't covered. "
                        "Start with something like 'We looked at this earlier — let me give you a totally different angle...' "
                        "Make it feel genuinely fresh and more insightful.\n\n"
                    )
                    break
    is_start_or_greeting = (
        not history_text.strip()
        or history_text.strip() == "This is the start of the session."
        or student_input.strip().lower() in ("hi", "hello", "hey", "hi there", "hello there")
        or (len(student_input.split()) <= 3 and any(w in student_input.lower() for w in ["hi", "hello", "hey"])))
    start_instruction = ""
    if is_start_or_greeting:
        start_instruction = (
            "You already asked which language they want. "
            "If the student names a language (e.g. English, Hindi, Telugu, Spanish), say we'll use that language and ask what they would like to learn about — say it IN that language. "
            "If they already ask a topic (e.g. explain the heart), use the language they used and answer. "
            "Do NOT assume a topic. Do NOT say 'I'd love to help with periodic table' or similar.\n\n"
        )

    quiz_context = ""
    if pending_quiz_question:
        quiz_context = (
            f"Note: You asked the student this quiz question last turn: \"{pending_quiz_question}\". "
            f"Their current message is their answer. Evaluate it warmly, then continue teaching.\n\n"
        )

    interruption_context_block = ""
    if interruption_context:
        partial = interruption_context.get("partial_response", "").strip()
        question = interruption_context.get("question_being_answered", "").strip()
        if partial and question:
            interruption_context_block = (
                "INTERRUPTION CONTEXT — read carefully:\n"
                "Aria was explaining: \"" + question + "\" and had said: \"" + partial + "\". "
                "The student just interrupted with a NEW question (see below). "
                "Answer the student's NEW question fully and clearly. Do NOT restart the previous explanation from the beginning. Do NOT repeat what you already said. "
                "Only address what they are asking now. No greeting like \"Hi there\".\n\n"
            )

    user_prompt = VOICE_USER_PROMPT.format(
        name=name,
        level=level,
        weak_topics=weak_topics,
        recent_topics=recent_topics,
        rag_context=rag_context or "No additional context.",
        history=history_text,
        already_explained=already_explained_note,
        quiz_context=quiz_context,
        interruption_context=interruption_context_block,
        start_instruction=start_instruction,
        student_input=student_input,
    )

    from agents.whiteboard_agent import generate_whiteboard, should_show_whiteboard
    from agents.teaching_planner import (
        generate_teaching_plan,
        plan_to_whiteboard_script,
        _detect_body_organ,
        _get_image_search_query,
        fetch_organ_image_url,
        fetch_image_as_data_url,
    )

    intent_task = asyncio.create_task(_classify_intent_fast(student_input, history_text))
    try:
        meta = await asyncio.wait_for(intent_task, timeout=5.0)
    except Exception:
        meta = {"topic": "", "intent": "explain", "emotion": "neutral", "quiz_question": "", "language": "en"}

    intent = meta.get("intent", "explain")
    if should_show_whiteboard(student_input, intent) and intent in ("explain", "clarify"):
        plan = await generate_teaching_plan(
            student_question=student_input,
            language_hint=meta.get("language", "en"),
            level=student_context.get("grade_level", "middle_school"),
            conversation_context=history_text,
            already_explained=bool(already_explained_note),
        )
        if plan and plan.get("steps"):
            image_url = None
            # Get image search query for any science concept (body organs + photosynthesis, DNA, water cycle, etc.)
            image_query = _get_image_search_query(student_input, history_text or "")
            if image_query:
                raw_url = await fetch_organ_image_url(image_query)
                if raw_url:
                    # Embed image as data URL so it displays on whiteboard (avoids CORS)
                    image_url = await fetch_image_as_data_url(raw_url) or raw_url
            wb_script, image_intro_voice = plan_to_whiteboard_script(
                plan, image_url=image_url, image_intro_voice=None
            )
            all_voices = [s.get("voice", "").strip() for s in plan["steps"] if s.get("voice")]
            if image_intro_voice:
                all_voices = [image_intro_voice] + all_voices
            if all_voices:
                # Single phase: metadata, whiteboard script, then all steps (key points + diagram) in order
                yield (
                    f"__METADATA__:"
                    f"{plan.get('topic', '')}|"
                    f"{intent}|"
                    f"{meta.get('emotion', 'neutral')}|"
                    f"{meta.get('quiz_question', '')}|"
                    f"{meta.get('language', 'en')}"
                )
                yield f"__WHITEBOARD__:{json.dumps(wb_script)}"
                for voice in all_voices:
                    if voice:
                        yield voice
                return
        # plan failed or empty — fall through to stream path

    whiteboard_task = None
    whiteboard_yielded = False
    metadata_yielded = False
    buffer = ""
    full_response = []
    sentence_count = 0

    if should_show_whiteboard(student_input, intent):
        whiteboard_task = asyncio.create_task(
            generate_whiteboard(
                student_question=student_input,
                expected_sentence_count=4,
                intent=intent,
            )
        )

    try:
        stream = await client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": VOICE_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.85,
            max_tokens=260,
            stream=True,
        )

        async for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta is None:
                continue

            buffer += delta
            sentences, buffer = _split_sentences(buffer)

            for sentence in sentences:
                sentence = sentence.strip()
                if not sentence:
                    continue

                full_response.append(sentence)
                sentence_count += 1

                # Emit metadata (with language) before first sentence so TTS can use correct voice
                if sentence_count == 1 and not metadata_yielded:
                    yield (
                        f"__METADATA__:"
                        f"{meta.get('topic', '')}|"
                        f"{meta.get('intent', 'explain')}|"
                        f"{meta.get('emotion', 'neutral')}|"
                        f"{meta.get('quiz_question', '')}|"
                        f"{meta.get('language', 'en')}"
                    )
                    metadata_yielded = True

                yield sentence  # → goes to TTS immediately

                # Emit whiteboard as soon as it's ready (task was started at stream start)
                if whiteboard_task is not None and whiteboard_task.done() and not whiteboard_yielded:
                    try:
                        wb_script = whiteboard_task.result()
                        if wb_script is not None:
                            yield f"__WHITEBOARD__:{json.dumps(wb_script)}"
                            whiteboard_yielded = True
                    except Exception:
                        pass

        # Yield any leftover text
        remainder = buffer.strip()
        if remainder and len(remainder) > 4:
            full_response.append(remainder)
            sentence_count += 1
            yield remainder

    except asyncio.CancelledError:
        logger.info("Orchestrator stream cancelled")
        if whiteboard_task:
            whiteboard_task.cancel()
        return
    except Exception as e:
        logger.error(f"Orchestrator stream error: {e}", exc_info=True)
        yield "I am sorry, I had a little trouble there. Could you ask me again?"
        yield "__METADATA__:||neutral|"
        return

    # Yield metadata if not already sent (e.g. no sentences or error path)
    if not metadata_yielded:
        try:
            meta = await asyncio.wait_for(intent_task, timeout=5.0)
        except Exception as e:
            logger.warning(f"Intent classification failed: {e}")
            meta = {
                "topic": _guess_topic(student_input),
                "intent": "explain",
                "emotion": "neutral",
                "quiz_question": "",
                "language": "en",
            }
        yield (
            f"__METADATA__:"
            f"{meta.get('topic', '')}|"
            f"{meta.get('intent', 'explain')}|"
            f"{meta.get('emotion', 'neutral')}|"
            f"{meta.get('quiz_question', '')}|"
            f"{meta.get('language', 'en')}"
        )

    # Collect whiteboard if not already yielded (e.g. ready during sentence stream)
    if whiteboard_task is not None and not whiteboard_yielded:
        try:
            whiteboard_script = await asyncio.wait_for(whiteboard_task, timeout=12.0)
            if whiteboard_script is not None:
                yield f"__WHITEBOARD__:{json.dumps(whiteboard_script)}"
        except asyncio.TimeoutError:
            logger.warning("Whiteboard generation timed out — skipping")
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.warning(f"Whiteboard task error: {e}")


async def _classify_intent_fast(student_input: str, history_text: str) -> dict:
    prompt = f"""Classify this student message in a science tutoring session.
Respond ONLY with compact JSON, no explanation.

History (last few turns):
{history_text[-400:]}

Student said: "{student_input}"

JSON format:
{{"topic": "<main science topic or empty>", "intent": "<explain|quiz|clarify|check_answer|greeting|off_topic|session_recap>", "emotion": "<neutral|confused|excited|frustrated|bored>", "quiz_question": "<follow-up quiz question or empty string>", "language": "<iso 639-1: en|es|fr|de|hi|te|ta|kn|ml|mr|gu|pa|bn|od|zh|ja|ar|pt|it|nl|ko|ru — use 'te' for Telugu, 'hi' for Hindi, 'ta' for Tamil; match the language the student wrote or spoke in>"}}"""

    try:
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=120,
        )
        raw = response.choices[0].message.content.strip()
        raw = re.sub(r'^```(?:json)?\s*', '', raw)
        raw = re.sub(r'\s*```$', '', raw)
        out = json.loads(raw)
        # Normalize language to 2-letter code; default en
        lang = (out.get("language") or "en").strip().lower()[:2]
        allowed = "en es fr de hi te ta kn ml mr gu pa bn od zh ja ar pt it nl ko ru".split()
        if not lang or lang not in allowed:
            lang = "en"
        # If student message contains Telugu script, force Telugu (so TTS uses Sarvam)
        if _has_telugu_script(student_input):
            lang = "te"
        out["language"] = lang
        return out
    except Exception as e:
        logger.warning(f"Intent classification error: {e}")
        return {
            "topic": _guess_topic(student_input),
            "intent": "explain",
            "emotion": "neutral",
            "quiz_question": "",
            "language": "en",
        }


def _has_telugu_script(text: str) -> bool:
    """True if text contains any Telugu script character (Unicode U+0C00–U+0C7F)."""
    if not text:
        return False
    for ch in text:
        if "\u0c00" <= ch <= "\u0c7f":
            return True
    return False


def _guess_topic(text: str) -> str:
    text = text.lower()
    for keyword, topic in [
        ("photosynthesis", "Photosynthesis"), ("cell", "Cell Biology"),
        ("dna", "DNA"), ("gene", "Genetics"), ("evolution", "Evolution"),
        ("heart", "Cardiovascular System"), ("blood", "Circulatory System"),
        ("lung", "Respiratory System"), ("brain", "Nervous System"),
        ("atom", "Atomic Structure"), ("molecule", "Molecules"),
        ("acid", "Acids and Bases"), ("react", "Chemical Reactions"),
        ("force", "Forces"), ("gravity", "Gravity"), ("energy", "Energy"),
        ("wave", "Waves"), ("light", "Light"), ("electric", "Electricity"),
        ("magnet", "Magnetism"), ("newton", "Newton's Laws"),
        ("ecosystem", "Ecosystems"), ("climate", "Climate"),
    ]:
        if keyword in text:
            return topic
    return ""


async def run_orchestrator(
    student_input: str,
    student_context: dict,
    conversation_history: list,
    session_id: str,
    pending_quiz_question: str = "",
    rag_context: str = "",
) -> dict:
    """Non-streaming wrapper for the /chat REST endpoint."""
    parts = []
    meta = {"topic": "", "intent": "explain", "emotion": "neutral", "quiz_question": ""}

    async for chunk in run_orchestrator_stream(
        student_input=student_input,
        student_context=student_context,
        conversation_history=conversation_history,
        session_id=session_id,
        pending_quiz_question=pending_quiz_question,
        rag_context=rag_context,
    ):
        if chunk.startswith("__METADATA__:"):
            try:
                raw = chunk.replace("__METADATA__:", "")
                topic, intent, emotion, quiz_q = raw.split("|")
                meta = {"topic": topic, "intent": intent, "emotion": emotion, "quiz_question": quiz_q}
            except Exception:
                pass
        elif chunk.startswith("__WHITEBOARD__:"):
            pass  # REST endpoint doesn't use whiteboard
        else:
            parts.append(chunk)

    return {
        "final_response": " ".join(parts),
        "topic": meta["topic"],
        "intent": meta["intent"],
        "emotion": meta["emotion"],
        "quiz_question": meta["quiz_question"],
        "confusion_detected": meta["emotion"] in ("confused", "frustrated"),
        "subject": "science",
        "quiz_answer_eval": {},
    }