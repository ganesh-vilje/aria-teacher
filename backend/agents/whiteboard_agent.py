"""
FILE: backend/agents/whiteboard_agent.py

Generates a structured animated whiteboard script in parallel with Aria's voice response.

How it works:
  1. Student asks a question ("explain how the heart works")
  2. orchestrator.py calls generate_whiteboard() as an asyncio.create_task()
  3. GPT-4o returns a WhiteboardScript JSON — a list of steps
  4. Each step has a sentence_index — when Aria speaks sentence N, step N animates
  5. Backend emits __WHITEBOARD__:<json> after all sentences are yielded
  6. Frontend receives it and animates SVG elements step by step as Aria speaks

Returns None for questions that don't need a whiteboard (greetings, quiz answers, etc.)
"""

import asyncio
import json
import logging
import re
from typing import Optional

from openai import AsyncOpenAI
from config import settings

logger = logging.getLogger(__name__)
client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)


# ── Whiteboard system prompt ──────────────────────────────────────────────────

WHITEBOARD_SYSTEM = """You are an expert science teacher and visual educator. Design whiteboard content exactly as a teacher would write and draw on a real board: like a neat classroom whiteboard with equations, clear layout, step-by-step derivation, and simple diagrams.

TEACHER-STYLE LAYOUT (like a real whiteboard):
- Write as a teacher would: one concept or equation per line; leave vertical spacing between logical groups (use divider elements or blank space).
- For math/physics: use "equation" and "text" elements — partial derivatives (∂f/∂x), integrals (∫), limits (lim), vectors, and key formulas (e.g. F = ma). One equation or short expression per element where possible.
- For diagrams: use simple shapes (rect, ellipse) and arrows; minimal overlapping; labels beside or below shapes, not on top of them.
- Keep each step focused: add 1–4 elements per step so the board builds clearly. Use "divider" or spacing to separate sections.
- No overlapping: place text and shapes so they do not overlap. Use coordinates to spread content (e.g. step 1 at y=10–25, step 2 at y=35–50, step 3 at y=60–75). Leave at least 18–20 units between shape centers horizontally so shapes and their labels do not collide. Labels are rendered BELOW each shape by the app — so use short labels (1–3 words) and place shapes with enough vertical gap (e.g. 15+ units) so the space below each shape is clear.

CRITICAL — TOPIC MATCH:
- The whiteboard must show EXACTLY what the student asked for. If they asked for "periodic table", the topic is "Periodic Table" and the content must be about elements, groups, periods — never a different topic (e.g. water cycle, heart, photosynthesis).
- The "topic" field and every label/element must match the student's question. Never substitute another concept.

CRITICAL — HEART vs HEAT (different words):
- HEART = the organ that pumps blood (atria, ventricles, chambers). If the student asked for "heart" or "diagram of heart", draw THE HEART ORGAN only.
- HEAT = temperature, thermal energy (conduction, convection, radiation). Never draw heat transfer when the student asked for the heart organ.
- If the question contains "heart" (and not "heat transfer"), the topic is the heart organ. The "topic" field must be "Heart" or "Heart Diagram", and content must be atria, ventricles, blood flow — never conduction/convection/radiation.

RULES:
1. Return ONLY valid JSON — no markdown, no code fences
2. Coordinates 0–100 (percentage). Origin (0,0) = top-left. Use full vertical space (y from 5 to 95) to avoid crowding.
3. Each step = one sentence Aria speaks (sentence_index 0, 1, 2...). STEP 0 must always be the key points Aria will explain (3–5 short bullet/text items) so the student sees the outline from the very start. Steps 1+ add the diagram, details, or equations.
4. Elements in each step are ADDED; earlier steps remain visible
5. Max 4 new elements per step (step 0: key points only; steps 1+: shapes/diagram). Short labels (1–5 words) for shapes
6. Color: blues for structure, reds/pinks for key parts, greens for processes, amber for labels
7. Biology: anatomical shapes + arrows. Physics: equations (use "equation" kind) + force arrows + simple diagrams. Chemistry: structures, equations, periodic table. Definitions: key term at top, sub-concepts below."""


WHITEBOARD_USER = """Student question: "{question}"
Aria will speak {sentence_count} sentences to answer this.
Create a whiteboard with exactly {sentence_count} steps (one per sentence Aria speaks).

STEP 0 (sentence_index 0) — MANDATORY "Key points" from the start:
- The FIRST step must always be the main points Aria will explain. Write them on the board so the student sees the outline from the very beginning.
- In step 0, add 3–5 short bullet points (use "text" elements with size "body" or "small", or use "step_label" for numbered points). Example: a title "Key points" at y=8, then "1. Chambers (atria, ventricles)" at y=18, "2. Blood flow direction" at y=26, "3. Valves" at y=34, "4. Circulation" at y=42 — all in the diagram zone (x=25–90). No shapes or arrows in step 0; only the written points.
- This way the whiteboard shows what Aria is about to explain from the start. Steps 1, 2, 3... then add the diagram, details, or equations.

Style: like a teacher writing on a real whiteboard — clear equations or labels per line, step-by-step, good spacing. For diagrams (steps 1+): place shapes so their centers are at least 18–20 units apart. Use vertical bands. Labels are drawn below each shape automatically — use short labels (1–3 words).

CRITICAL: The "topic" and every element on the whiteboard must match EXACTLY what the student asked.
- If they asked for HEART or "diagram of heart" or "functionality of heart", draw the HEART ORGAN (atria, ventricles, chambers, blood flow). Do NOT draw heat transfer (conduction, convection, radiation). Heart = organ. Heat = temperature.
- If they asked for periodic table, draw elements/groups/periods. If they asked for water cycle, draw evaporation, condensation, precipitation. Never substitute a different topic.

Required focus for this question: {whiteboard_type}

LAYOUT RULES (critical for readability):
- Step 0: only key-point text/step_label in diagram zone (x=25–90, y=8–50). No shapes in step 0.
- Steps 1+: reserve LEFT column for step_label only (x=2, y=15, 30, 45, 60). Put diagram content (shapes, arrows, text, equation) in x=25–95, y=10–90. Space shapes at least 22 units apart. Use vertical bands: row 1 y=15-28, row 2 y=38-52, row 3 y=62-78.
- Use at most 2 shapes per step (steps 1+). Short labels (1-3 words) on shapes.

Return ONLY this JSON structure, no other text:
{{
  "topic": "<topic in 3-5 words>",
  "type": "<diagram|process|equation|definition|mixed>",
  "steps": [
    {{
      "sentence_index": 0,
      "elements": [
        {{
          "kind": "<shape|arrow|text|equation|step_label|highlight_box|divider>",

          // if kind = shape:
          "shape": "<rect|ellipse|circle>",
          "x": 50, "y": 20, "w": 30, "h": 20,
          "fill": "#dbeafe", "stroke": "#2563eb", "stroke_width": 2,
          "label": "short label", "label_color": "#1e3a6b", "label_size": 13,

          // if kind = arrow:
          "x1": 30, "y1": 50, "x2": 70, "y2": 50,
          "color": "#374151", "stroke_width": 2, "label": "optional",

          // if kind = text:
          "x": 50, "y": 10,
          "text": "Title Here",
          "size": "<title|heading|body|small>",
          "color": "#111827", "bold": true, "align": "<left|center|right>",

          // if kind = equation:
          "x": 50, "y": 80,
          "text": "F = ma",
          "label": "Newton 2nd Law",

          // if kind = step_label:
          "x": 5, "y": 20, "number": 1,
          "text": "Blood enters", "color": "#1d4ed8",

          // if kind = highlight_box:
          "x": 10, "y": 10, "w": 80, "h": 15,
          "fill": "#fef3c7", "border": "#d97706",

          // if kind = divider:
          "y": 50, "color": "#e5e7eb"
        }}
      ]
    }}
  ]
}}"""


# ── Helpers ───────────────────────────────────────────────────────────────────

def _whiteboard_type(question: str) -> str:
    """Classify what kind of whiteboard is most appropriate."""
    q = question.lower()
    # HEART (organ) must be checked before HEAT (temperature) — avoid confusion
    if "heart" in q and "heat" not in q:
        return "HEART (the organ that pumps blood) — draw heart diagram: atria, ventricles, chambers, blood flow. NOT heat transfer."
    if any(w in q for w in ["heat transfer", "conduction", "convection", "radiation", "heat flow"]):
        return "heat transfer — conduction, convection, radiation; temperature flow"
    if any(w in q for w in ["periodic table", "periodic", "elements", "chemical elements", "mendeleev"]):
        return "periodic table — grid of elements, groups (columns), periods (rows); match EXACTLY what the student asked"
    if any(w in q for w in ["formula", "equation", "calculate", "solve", "speed", "force", "momentum"]):
        return "equations and step-by-step mathematical working"
    if any(w in q for w in ["what is", "define", "meaning", "what does", "what are"]):
        return "definition — key term large at top, sub-concepts appearing one by one"
    if any(w in q for w in ["structure", "parts", "anatomy", "organ", "cell", "molecule", "atom", "blood", "lung", "brain"]):
        return "labeled structural or anatomical diagram, parts appearing one by one"
    if any(w in q for w in ["reaction", "react", "combine", "product", "chemical"]):
        return "chemical reaction equation and diagram"
    if any(w in q for w in ["water cycle", "evaporation", "condensation", "precipitation"]):
        return "water cycle — evaporation, condensation, precipitation, collection; clear steps and arrows"
    return "labeled process diagram with steps and arrows"


def should_show_whiteboard(student_input: str, intent: str) -> bool:
    """
    Show whiteboard whenever the student asks for an explanation, diagram, or to use the board.
    Only skip for pure greetings, quiz answers, or off-topic. Prefer showing the board if in doubt.
    """
    if intent in ("greeting", "off_topic", "check_answer"):
        return False
    words = student_input.strip().split()
    if len(words) < 2:
        return False
    triggers = [
        "explain", "how does", "how do", "what is", "what are",
        "describe", "show me", "tell me about", "teach me",
        "what happens", "why does", "why do", "process", "steps",
        "structure", "parts", "diagram", "formula", "equation",
        "how is", "what causes", "how are", "heart", "periodic", "table",
        "functionality", "whiteboard", "using the board", "with the whiteboard",
        "write", "draw", "show on the board", "put on the board",
    ]
    q = student_input.lower()
    if any(t in q for t in triggers):
        return True
    # If intent is explain/question and question is long enough, show board
    if intent == "explain" and len(words) >= 3:
        return True
    return False


# ── Main generator ────────────────────────────────────────────────────────────

async def generate_whiteboard(
    student_question: str,
    expected_sentence_count: int,
    intent: str = "explain",
) -> Optional[dict]:
    """
    Generate a WhiteboardScript JSON for the given question.
    Returns None if the question doesn't warrant a whiteboard.

    Runs IN PARALLEL with run_orchestrator_stream — whiteboard is ready
    by the time Aria finishes speaking her first 1-2 sentences.
    """
    if not should_show_whiteboard(student_question, intent):
        logger.debug(f"Whiteboard skipped — intent={intent!r}, q={student_question[:50]!r}")
        return None

    wb_type = _whiteboard_type(student_question)
    sentence_count = max(2, min(expected_sentence_count, 6))  # clamp to 2-6 steps
    q_lower = student_question.lower()
    heart_hint = ""
    if "heart" in q_lower and "heat transfer" not in q_lower:
        heart_hint = "\n\nIMPORTANT: The student asked for the HEART (the organ that pumps blood). Draw the heart diagram with atria, ventricles, chambers. Do NOT draw heat transfer (conduction, convection, radiation).\n\n"

    try:
        response = await client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": WHITEBOARD_SYSTEM},
                {"role": "user", "content": WHITEBOARD_USER.format(
                    question=student_question,
                    sentence_count=sentence_count,
                    whiteboard_type=wb_type,
                ) + heart_hint},
            ],
            temperature=0.3,
            max_tokens=2000,
            response_format={"type": "json_object"},  # guaranteed JSON output
        )

        raw = response.choices[0].message.content.strip()
        # Strip accidental markdown fences just in case
        raw = re.sub(r'^```(?:json)?\s*', '', raw)
        raw = re.sub(r'\s*```$', '', raw)

        script = json.loads(raw)

        if "steps" not in script or not isinstance(script["steps"], list):
            logger.warning("Whiteboard JSON missing 'steps' — discarding")
            return None

        steps = script["steps"]
        if len(steps) == 0:
            logger.warning("Whiteboard has 0 steps — discarding")
            return None

        # Guarantee step 0 has key-point content so user always sees points first
        step0 = steps[0] if steps else None
        step0_elems = (step0.get("elements") or []) if isinstance(step0, dict) else []
        has_key_points = any(
            (e.get("kind") == "text" or e.get("kind") == "step_label")
            for e in step0_elems if isinstance(e, dict)
        )
        if not has_key_points or not step0_elems:
            steps[0] = {
                "sentence_index": 0,
                "elements": [
                    {"kind": "text", "x": 50, "y": 8, "text": "Key points", "size": "title", "color": "#111827", "bold": True, "align": "center"},
                    {"kind": "text", "x": 50, "y": 20, "text": "1. Overview", "size": "body", "color": "#111827", "align": "left"},
                    {"kind": "text", "x": 50, "y": 30, "text": "2. Main idea", "size": "body", "color": "#111827", "align": "left"},
                    {"kind": "text", "x": 50, "y": 40, "text": "3. Details", "size": "body", "color": "#111827", "align": "left"},
                ],
            }
            logger.info("Whiteboard: replaced empty step 0 with default key points")

        logger.info(f"Whiteboard ready: topic={script.get('topic')!r}, steps={len(script['steps'])}")
        return script

    except json.JSONDecodeError as e:
        logger.warning(f"Whiteboard JSON parse failed: {e}")
        return None
    except asyncio.CancelledError:
        logger.info("Whiteboard generation cancelled (student interrupted)")
        return None
    except Exception as e:
        logger.error(f"Whiteboard generation error: {e}", exc_info=True)
        return None