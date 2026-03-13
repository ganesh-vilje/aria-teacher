"""
Teaching Planner — human-like flow: one LLM plans steps (voice + whiteboard action per step).
Each step = what to say + what to draw. Frontend plays voice then draws, like a real teacher.
For body organ questions, fetches a diagram image from the web and shows it on the whiteboard.
"""
import asyncio
import json
import logging
import re
from typing import Any, Optional

from openai import AsyncOpenAI
from config import settings

from agents.whiteboard_agent import should_show_whiteboard

logger = logging.getLogger(__name__)
client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

# Body organs we can show with a web-sourced diagram image
BODY_ORGAN_KEYWORDS = [
    "heart", "lung", "lungs", "liver", "kidney", "kidneys", "brain", "stomach",
    "intestine", "intestines", "pancreas", "spleen", "eye", "eyes", "ear", "ears",
    "skin", "muscle", "muscles", "bone", "bones", "blood", "kidney", "bladder",
    "thyroid", "adrenal", "gallbladder", "appendix", "trachea", "esophagus",
    "diaphragm", "spinal cord", "nervous system", "digestive system",
    "respiratory system", "circulatory system", "skeleton",
]


TEACHING_PLANNER_SYSTEM = """You are Aria — a passionate, warm, and enthusiastic science teacher. You genuinely love science and love helping students. The student hears your "voice" and sees the WHITEBOARD on the right.

VOICE vs WHITEBOARD — critical:
- "voice" = what you actually SAY out loud. It should sound like a REAL teacher speaking — warm, enthusiastic, with analogies and examples. NOT robotic or dry. 2–5 sentences per step. Use phrases like "So here's the really cool part...", "Think of it this way...", "It's kind of like when you...", "What's amazing is that...". Give real examples from daily life. Explain why it matters.
- "action" = ONE short key point written on the whiteboard (a few words only). The whiteboard is a summary; your spoken words are the real explanation.
- Example: voice = "So the heart actually has four chambers — two on the top called atria, and two on the bottom called ventricles. Think of the atria as the receiving rooms and the ventricles as the pumping rooms. Every time your heart beats, the ventricles squeeze blood out to your whole body. Pretty amazing for something the size of your fist, right?" Action = text "4 chambers: 2 atria + 2 ventricles".

HUMAN TEACHER TONE (every voice must sound like this):
- Start with natural phrases: "So...", "Okay, here's the thing about...", "Right, so...", "Now this is really interesting —", "Oh, this part is actually fascinating."
- Use analogies: "It's like...", "Think of it as...", "You know how [everyday thing]? It's basically the same idea."
- Show excitement: "What's incredible is...", "Here's what blew my mind when I first learned this..."
- Check understanding: End some steps with "Does that make sense?", "Pretty cool, right?", "Can you picture that?"
- Be encouraging: When explaining a difficult step, say "I know this sounds complex but stay with me — it's actually quite simple."

WHITEBOARD KEY POINTS:
- Use "type": "text", "text": "<short key point>", "x": 18, "y": <band>, "size": "small", "color": "#0a0a0a", "align": "left", "bold": false. One key point per step. Y-bands: 12, 22, 32, 42, 52, 62, 72, 82.

DIAGRAM IMAGE (system shows it — you don't draw it):
- When a diagram image is shown, the system displays it automatically. Do NOT say "I'm drawing" or "Let me draw." Say "Check out this diagram on the board — let me walk you through it!" or "Here's what [topic] actually looks like. Isn't that cool?" React naturally like a teacher pointing at a real classroom board.

EXPLAIN EACH PART (diagram already shown):
- If asked to "explain each part" / "explain the diagram": A diagram is already on board. Create 4–6 steps, each naming ONE part and explaining it enthusiastically in the voice. Use y 62, 70, 78, 84, 90 for text (below the image). One part per step.

ADAPT TO TOPIC:
- Anatomy: Explain each part with excitement and analogies; write one short label per step.
- Laws/formulas: Explain the meaning with examples ("So F = ma basically means..."); write the formula or key phrase on board.
- Processes: Walk through each step conversationally; write short labels.

LAYOUT: One element per step. No image: Y-bands step 0→y 8–18, step 1→y 22–32, step 2→y 36–46, step 3→y 50–60, step 4→y 64–74, step 5→y 78–88. With image: use y 62, 70, 78, 84, 90. x 15–85. Coordinates 0–100 (%).

Return ONLY valid JSON:
{
  "topic": "<short topic title>",
  "steps": [
    { "voice": "<warm, enthusiastic 2-5 sentence explanation with analogy/example>", "action": { "type": "text", "text": "<short key point>", "x": 18, "y": 12, "size": "small", "color": "#0a0a0a", "align": "left", "bold": false } },
    ...
  ]
}
4–6 steps. Respond ONLY in the student's language. Only science topics."""

TEACHING_PLANNER_USER = """Student question: "{question}"
Student's language (respond ONLY in this language): {language_hint}
Academic level: {level}
{conversation_context}
{variation_hint}
If the student asks to "explain each part" or "explain the diagram" or "explain every part": use the recent conversation to know WHICH organ/diagram (e.g. brain, heart). Create steps that name and explain EACH part enthusiastically. Use y 62, 70, 78, 84, 90 for text (below the diagram). One part per step.

Otherwise create a teaching plan where:
1. Each "voice" = warm, enthusiastic paragraph (2–5 sentences) with analogy/real-life example. Sound like a real excited teacher, NOT a textbook.
2. "action" = one short key point (type "text", size "small", bold false, color "#0a0a0a", align "left").
3. Use 4–6 steps. When a diagram image is shown first, put all text at y 62 or below.
Return only the JSON object."""


def _detect_body_organ(question: str) -> Optional[str]:
    """If the question is about a body organ, return a short label for search (e.g. 'human heart'). Else None."""
    q = (question or "").lower().strip()
    for kw in BODY_ORGAN_KEYWORDS:
        if kw in q:
            # Prefer "human X" for anatomy
            if kw in ("heart", "lung", "lungs", "liver", "kidney", "kidneys", "brain", "stomach",
                      "pancreas", "spleen", "eye", "eyes", "ear", "ears", "skin", "muscle", "muscles",
                      "bone", "bones", "bladder", "thyroid", "gallbladder", "trachea", "esophagus",
                      "diaphragm", "spinal cord", "appendix", "adrenal"):
                return f"human {kw} diagram"
            if kw in ("intestine", "intestines", "blood", "digestive system", "respiratory system",
                      "circulatory system", "nervous system", "skeleton"):
                return f"{kw} diagram"
    return None


# Maps science topic keywords → exact image search query
_SCIENCE_IMAGE_MAP: dict[str, str] = {
    "photosynthesis": "photosynthesis diagram labeled",
    "mitosis": "mitosis stages diagram labeled",
    "meiosis": "meiosis diagram labeled",
    "cell division": "cell division diagram labeled",
    "dna structure": "DNA double helix structure labeled",
    "dna": "DNA structure diagram labeled",
    "rna": "RNA structure diagram labeled",
    "chromosome": "chromosome structure diagram labeled",
    "plant cell": "plant cell diagram labeled",
    "animal cell": "animal cell diagram labeled",
    "cell structure": "animal cell diagram labeled",
    "cell membrane": "cell membrane structure diagram",
    "neuron": "neuron structure diagram labeled",
    "synapse": "synapse diagram labeled",
    "water cycle": "water cycle diagram labeled",
    "food chain": "food chain diagram labeled",
    "food web": "food web diagram labeled",
    "solar system": "solar system planets diagram labeled",
    "atom structure": "atom structure diagram labeled",
    "atomic structure": "atom structure diagram labeled",
    "atom": "atom structure diagram labeled",
    "molecule": "molecule structure diagram",
    "periodic table": "periodic table of elements full",
    "ecosystem": "ecosystem diagram labeled",
    "osmosis": "osmosis diagram labeled",
    "diffusion": "diffusion diagram labeled",
    "volcano": "volcano cross section diagram labeled",
    "earthquake": "earthquake fault diagram labeled",
    "tectonic": "tectonic plates diagram labeled",
    "continental drift": "continental drift pangea diagram",
    "greenhouse effect": "greenhouse effect diagram labeled",
    "electromagnetic spectrum": "electromagnetic spectrum diagram labeled",
    "human body": "human body systems diagram labeled",
    "digestive system": "digestive system diagram labeled",
    "respiratory system": "respiratory system diagram labeled",
    "circulatory system": "circulatory system diagram labeled",
    "nervous system": "nervous system diagram labeled",
    "skeleton": "human skeleton diagram labeled",
    "photoreceptor": "retina photoreceptor diagram",
    "eye structure": "human eye structure diagram labeled",
    "ear structure": "human ear structure diagram labeled",
    "chemical reaction": "chemical reaction diagram",
    "combustion": "combustion reaction diagram",
    "electrolysis": "electrolysis diagram labeled",
    "refraction": "light refraction diagram labeled",
    "reflection": "light reflection diagram labeled",
    "black hole": "black hole diagram labeled",
    "galaxy": "galaxy structure diagram",
    "cell cycle": "cell cycle diagram labeled",
    "protein synthesis": "protein synthesis diagram labeled",
    "transcription": "dna transcription diagram labeled",
    "translation": "mrna translation diagram labeled",
    "blood flow": "heart blood flow diagram labeled",
    "immune system": "immune system diagram labeled",
    "endocrine system": "endocrine system glands diagram",
    "muscle": "muscle structure diagram labeled",
    "bone": "bone structure diagram labeled",
    "kidney": "human kidney structure diagram labeled",
    "liver": "human liver diagram labeled",
    "lung": "human lung diagram labeled",
    "brain": "human brain diagram labeled",
    "heart": "human heart diagram labeled",
    "plant structure": "plant structure diagram labeled",
    "flower structure": "flower structure diagram labeled",
    "seed germination": "seed germination stages diagram",
    "nitrogen cycle": "nitrogen cycle diagram labeled",
    "carbon cycle": "carbon cycle diagram labeled",
    "oxygen cycle": "oxygen cycle diagram labeled",
    "rock cycle": "rock cycle diagram labeled",
    "wave": "wave diagram labeled amplitude frequency",
    "electric circuit": "electric circuit diagram labeled",
    "magnetic field": "magnetic field diagram labeled",
    "electric field": "electric field diagram labeled",
    "gravity": "gravity field diagram",
    "force": "forces diagram labeled",
    "lever": "lever diagram labeled",
    "pulley": "pulley system diagram labeled",
}


def _get_image_search_query(question: str, conversation_context: str = "") -> Optional[str]:
    """
    Return a DuckDuckGo image search query if this question warrants a real diagram image.
    Works for body organs AND any other science concept.
    Returns None if no image is needed.
    """
    q = (question or "").lower().strip()

    # Always show diagram for body organs
    organ = _detect_body_organ(question)
    if organ:
        return organ

    # "explain each part" / "explain the diagram" → infer concept from context
    if any(p in q for p in ["each part", "every part", "the parts", "explain the diagram", "explain diagram"]):
        organ = _detect_body_organ(conversation_context or "")
        if organ:
            return organ
        # Try science map on context too
        ctx = (conversation_context or "").lower()
        for kw, query in _SCIENCE_IMAGE_MAP.items():
            if kw in ctx:
                return query

    # Match against the known science image map (longest match wins)
    matched_kw = ""
    matched_query = ""
    for kw, query in _SCIENCE_IMAGE_MAP.items():
        if kw in q and len(kw) > len(matched_kw):
            matched_kw = kw
            matched_query = query
    if matched_query:
        return matched_query

    # Student explicitly asks for image/picture/diagram of X — extract the concept
    explicit_triggers = ["image of", "picture of", "diagram of", "photo of", "show me image", "show me a diagram",
                         "show me the diagram", "show the image", "show me a picture"]
    for trigger in explicit_triggers:
        if trigger in q:
            after = q.split(trigger, 1)[1].strip()
            if after:
                concept = " ".join(after.split()[:5]).strip("?.! ")
                if len(concept) > 2:
                    return f"{concept} diagram labeled"

    return None


def _fetch_organ_image_url_sync(search_query: str) -> Optional[str]:
    """Run DuckDuckGo image search and return first result URL. Blocking."""
    try:
        from duckduckgo_search import DDGS
        with DDGS() as ddgs:
            results = list(ddgs.images(search_query, max_results=5))
        for r in results:
            url = (r.get("image") or r.get("thumbnail") or r.get("url") or "").strip()
            if url and url.startswith("http"):
                return url
        return None
    except Exception as e:
        logger.warning("Organ image search failed: %s", e)
        return None


async def fetch_organ_image_url(search_query: str, timeout: float = 4.0) -> Optional[str]:
    """Async wrapper for image search (runs in thread pool)."""
    try:
        loop = asyncio.get_event_loop()
        return await asyncio.wait_for(
            loop.run_in_executor(None, _fetch_organ_image_url_sync, search_query),
            timeout=timeout,
        )
    except asyncio.TimeoutError:
        logger.warning("Organ image search timed out")
        return None


async def fetch_image_as_data_url(url: str, timeout: float = 5.0) -> Optional[str]:
    """Fetch image from URL and return as data URL so the whiteboard can display it without CORS issues."""
    try:
        import httpx
        async with httpx.AsyncClient(follow_redirects=True, timeout=timeout) as client:
            r = await client.get(url)
            r.raise_for_status()
            content = r.content
            ct = (r.headers.get("content-type") or "image/jpeg").split(";")[0].strip()
            if "png" in ct.lower():
                mime = "image/png"
            elif "gif" in ct.lower():
                mime = "image/gif"
            elif "webp" in ct.lower():
                mime = "image/webp"
            else:
                mime = "image/jpeg"
            b64 = __import__("base64").b64encode(content).decode("ascii")
            return f"data:{mime};base64,{b64}"
    except Exception as e:
        logger.warning("Fetch image as data URL failed: %s", e)
        return None


def _action_to_element(action: dict, step_index: int, y_offset: float = 0) -> dict:
    """Convert planner action to WhiteboardElement for frontend. y_offset pushes elements down (e.g. below an image)."""
    t = (action.get("type") or "text").lower()
    el: dict[str, Any] = {}

    if t == "circle":
        x = float(action.get("x", 50))
        y = float(action.get("y", 40)) + y_offset
        r = float(action.get("radius", 10))
        el = {
            "kind": "shape",
            "shape": "circle",
            "x": x - r,
            "y": y - r,
            "w": r * 2,
            "h": r * 2,
            "fill": action.get("fill", "#dbeafe"),
            "stroke": action.get("stroke", "#2563eb"),
            "stroke_width": 2,
            "label": action.get("label", ""),
            "label_color": "#1e3a6b",
            "label_size": 9,
        }
    elif t == "ellipse":
        ey = float(action.get("y", 40)) + y_offset
        el = {
            "kind": "shape",
            "shape": "ellipse",
            "x": float(action.get("x", 40)) - float(action.get("w", 15)) / 2,
            "y": ey - float(action.get("h", 10)) / 2,
            "w": float(action.get("w", 15)),
            "h": float(action.get("h", 10)),
            "fill": action.get("fill", "#dbeafe"),
            "stroke": action.get("stroke", "#2563eb"),
            "stroke_width": 2,
            "label": action.get("label", ""),
            "label_color": "#1e3a6b",
            "label_size": 9,
        }
    elif t == "rect":
        el = {
            "kind": "shape",
            "shape": "rect",
            "x": float(action.get("x", 20)),
            "y": float(action.get("y", 25)) + y_offset,
            "w": float(action.get("w", 30)),
            "h": float(action.get("h", 20)),
            "fill": action.get("fill", "#fef3c7"),
            "stroke": action.get("stroke", "#d97706"),
            "stroke_width": 2,
            "label": action.get("label", ""),
            "label_color": "#92400e",
            "label_size": 9,
        }
    elif t == "line":
        el = {
            "kind": "arrow",
            "x1": float(action.get("x1", 30)),
            "y1": float(action.get("y1", 50)) + y_offset,
            "x2": float(action.get("x2", 70)),
            "y2": float(action.get("y2", 50)) + y_offset,
            "color": action.get("color", "#374151"),
            "stroke_width": 2,
            "label": action.get("label", ""),
        }
    elif t == "arrow":
        el = {
            "kind": "arrow",
            "x1": float(action.get("x1", 25)),
            "y1": float(action.get("y1", 45)) + y_offset,
            "x2": float(action.get("x2", 75)),
            "y2": float(action.get("y2", 45)) + y_offset,
            "color": action.get("color", "#374151"),
            "stroke_width": 2,
            "label": action.get("label", ""),
        }
    elif t == "text":
        # Key points: small (8-9px), plain (not bold), black; voice does the real explaining
        el = {
            "kind": "text",
            "text": action.get("text", ""),
            "x": float(action.get("x", 50)),
            "y": float(action.get("y", 75)) + y_offset,
            "size": action.get("size", "small"),
            "color": action.get("color", "#0a0a0a"),
            "bold": bool(action.get("bold", False)),
            "align": action.get("align", "left"),
        }
    elif t == "equation":
        el = {
            "kind": "equation",
            "text": action.get("text", ""),
            "x": float(action.get("x", 50)),
            "y": float(action.get("y", 80)) + y_offset,
            "label": action.get("label", ""),
        }
    elif t == "image":
        el = {
            "kind": "image",
            "url": (action.get("url") or "").strip(),
            "x": float(action.get("x", 15)),
            "y": float(action.get("y", 10)),
            "w": float(action.get("w", 70)),
            "h": float(action.get("h", 50)),
        }
    else:
        el = {
            "kind": "text",
            "text": str(action.get("text", "")),
            "x": 50,
            "y": 50 + y_offset,
            "size": "tiny",
            "color": "#111827",
            "align": "center",
        }
    return el


def plan_to_whiteboard_script(plan: dict, image_url: Optional[str] = None, image_intro_voice: Optional[str] = None) -> tuple[dict, Optional[str]]:
    """
    Convert teaching plan to WhiteboardScript. If image_url is set (e.g. for body organ),
    prepend a step that shows the image. Returns (script_dict, intro_voice_for_tts).
    """
    topic = (plan.get("topic") or "Explanation").strip()[:80]
    steps_in = plan.get("steps") or []
    steps_out = []
    intro_voice = None

    # When we show an image (e.g. body organ), put ALL text/diagram steps below it so nothing overlaps
    text_y_offset = 0
    if image_url and (image_url.startswith("http") or image_url.startswith("data:")):
        steps_out.append({
            "sentence_index": 0,
            "elements": [{
                "kind": "image",
                "url": image_url,
                "x": 15,
                "y": 8,
                "w": 70,
                "h": 50,
            }],
        })
        intro_voice = image_intro_voice or "Here is a diagram from the web. Let me explain the parts."
        text_y_offset = 52  # image ends at 8+50=58; push content below (y 12 -> 64, etc.)

    for i, s in enumerate(steps_in):
        action = s.get("action") or {}
        element = _action_to_element(action, i, y_offset=text_y_offset)
        steps_out.append({
            "sentence_index": len(steps_out),
            "elements": [element],
        })

    script = {
        "topic": topic,
        "type": "diagram",
        "steps": steps_out,
    }
    return script, intro_voice


async def generate_teaching_plan(
    student_question: str,
    language_hint: str = "en",
    level: str = "middle_school",
    conversation_context: str = "",
    already_explained: bool = False,
) -> Optional[dict]:
    """
    Call LLM to get a teaching plan: steps with voice + action per step.
    Returns None if the question doesn't warrant a whiteboard (e.g. greeting).
    conversation_context: recent Q&A so planner knows topic when student says "explain each part".
    already_explained: if True, force a different angle/analogy from last time.
    """
    if not should_show_whiteboard(student_question, "explain"):
        return None

    conv_block = f"Recent conversation (for context):\n{conversation_context}\n" if conversation_context.strip() else ""
    variation_hint = (
        "⚠️ VARIATION REQUIRED: This topic was already explained earlier. Use a COMPLETELY DIFFERENT approach: "
        "new analogy, different real-world example, go deeper, or explore a related subtopic. "
        "The voice paragraphs must be measurably different from anything in the recent conversation.\n"
        if already_explained else ""
    )

    try:
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": TEACHING_PLANNER_SYSTEM},
                {"role": "user", "content": TEACHING_PLANNER_USER.format(
                    question=student_question,
                    language_hint=language_hint,
                    level=level,
                    conversation_context=conv_block,
                    variation_hint=variation_hint,
                )},
            ],
            temperature=0.7 if already_explained else 0.55,
            max_tokens=1800,
        )
        raw = response.choices[0].message.content.strip()
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
        plan = json.loads(raw)
        steps = plan.get("steps") or []
        if not steps:
            return None
        return plan
    except json.JSONDecodeError as e:
        logger.warning("Teaching planner JSON error: %s", e)
        return None
    except Exception as e:
        logger.warning("Teaching planner error: %s", e)
        return None
