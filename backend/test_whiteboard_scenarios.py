"""
Test multiple scenarios where the AI teacher should use the whiteboard to write and explain.
Validates: whiteboard is shown when appropriate, topic matches question, steps have elements.
Run from backend: python test_whiteboard_scenarios.py
Requires: .env with OPENAI_API_KEY
"""
import asyncio
import json
import os
import sys
from typing import List, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))

# Load .env so OPENAI_API_KEY is available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from agents.whiteboard_agent import (
    should_show_whiteboard,
    _whiteboard_type,
    generate_whiteboard,
)


# Scenarios: (question, intent, expect_whiteboard, topic_should_contain, topic_should_not_contain)
SCENARIOS = [
    # Heart (organ) — must NOT show heat transfer
    (
        "Explain the functionality of the heart using the whiteboard",
        "explain",
        True,
        ["heart", "Heart"],
        ["heat transfer", "Heat Transfer", "conduction", "convection", "radiation"],
    ),
    (
        "Draw a diagram of the heart",
        "explain",
        True,
        ["heart", "Heart"],
        ["heat transfer", "conduction", "convection"],
    ),
    # Heat transfer (physics)
    (
        "Explain heat transfer: conduction, convection and radiation",
        "explain",
        True,
        ["heat", "Heat", "conduction", "convection", "radiation"],
        [],
    ),
    # Periodic table
    (
        "Show me the periodic table and explain groups and periods",
        "explain",
        True,
        ["periodic", "Periodic", "element"],
        [],
    ),
    # Water cycle
    (
        "Explain the water cycle with a diagram",
        "explain",
        True,
        ["water", "Water", "cycle", "evaporation", "condensation"],
        [],
    ),
    # Physics / equations (teacher-style)
    (
        "Explain Newton's second law and write the equation",
        "explain",
        True,
        ["Newton", "F", "ma", "force"],
        [],
    ),
    (
        "What is photosynthesis? Draw the process",
        "explain",
        True,
        ["photosynthesis", "Photosynthesis"],  # chlorophyll/oxygen optional
        [],
    ),
    # Short but trigger words — should still show board
    (
        "heart diagram",
        "explain",
        True,
        ["heart", "Heart"],
        ["heat transfer", "conduction"],
    ),
    (
        "periodic table",
        "explain",
        True,
        ["periodic", "Periodic"],
        [],
    ),
    # Should NOT show whiteboard (greeting / off-topic)
    (
        "Hi there",
        "greeting",
        False,
        [],
        [],
    ),
    (
        "Hello",
        "greeting",
        False,
        [],
        [],
    ),
]


def validate_script(script: dict, scenario: tuple) -> Tuple[bool, List[str]]:
    """Returns (passed, list of error messages)."""
    _, _, expect_wb, should_contain, should_not_contain = scenario
    errors = []

    if script is None:
        if expect_wb:
            errors.append("Expected whiteboard but got None")
        return (not expect_wb, errors)
    if not expect_wb:
        errors.append("Expected no whiteboard but got a script")
        return (False, errors)

    topic = (script.get("topic") or "").lower()
    steps = script.get("steps") or []

    if not steps:
        errors.append("Script has no steps")
    for i, step in enumerate(steps):
        if not isinstance(step, dict):
            errors.append(f"Step {i} is not a dict")
            continue
        elems = step.get("elements") or []
        if not elems:
            errors.append(f"Step {i} has no elements")

    for word in should_contain:
        if word.lower() not in topic and word.lower() not in json.dumps(script).lower():
            # Allow in steps content
            full = json.dumps(script).lower()
            if word.lower() not in full:
                errors.append(f"Topic/content should suggest '{word}'")

    for word in should_not_contain:
        if word.lower() in topic or word.lower() in json.dumps(script).lower():
            errors.append(f"Topic/content should NOT contain '{word}' (heart vs heat)")

    return (len(errors) == 0, errors)


async def run_scenario(idx: int, scenario: tuple) -> dict:
    question, intent, expect_whiteboard, should_contain, should_not_contain = scenario
    show = should_show_whiteboard(question, intent)
    wb_type = _whiteboard_type(question)

    result = {
        "index": idx + 1,
        "question": question[:60] + ("..." if len(question) > 60 else ""),
        "intent": intent,
        "expect_whiteboard": expect_whiteboard,
        "should_show_whiteboard": show,
        "whiteboard_type_preview": wb_type[:50] + "..." if len(wb_type) > 50 else wb_type,
        "script": None,
        "topic": None,
        "steps_count": 0,
        "passed": False,
        "errors": [],
    }

    if not show and not expect_whiteboard:
        result["passed"] = True
        return result

    script = await generate_whiteboard(
        student_question=question,
        expected_sentence_count=4,
        intent=intent,
    )
    result["script"] = script
    if script:
        result["topic"] = script.get("topic")
        result["steps_count"] = len(script.get("steps", []))

    passed, errors = validate_script(script, scenario)
    result["passed"] = passed
    result["errors"] = errors
    return result


async def main():
    print("=" * 70)
    print("WHITEBOARD SCENARIOS — AI teacher uses whiteboard to explain topics")
    print("=" * 70)
    if not os.getenv("OPENAI_API_KEY"):
        print("ERROR: OPENAI_API_KEY not set in .env")
        sys.exit(1)

    results = []
    for i, scenario in enumerate(SCENARIOS):
        q = scenario[0]
        print(f"\n[{i+1}/{len(SCENARIOS)}] {q[:55]}...")
        r = await run_scenario(i, scenario)
        results.append(r)
        status = "PASS" if r["passed"] else "FAIL"
        print(f"    should_show={r['should_show_whiteboard']}, expect_wb={r['expect_whiteboard']}")
        if r["script"]:
            print(f"    topic={r['topic']!r}, steps={r['steps_count']}")
        if r["errors"]:
            for e in r["errors"]:
                print(f"    ERROR: {e}")
        print(f"    -> {status}")

    passed_count = sum(1 for r in results if r["passed"])
    print("\n" + "=" * 70)
    print(f"RESULT: {passed_count}/{len(results)} scenarios passed")
    print("=" * 70)

    # Optional: print one full script (heart) for manual inspection
    heart_result = next((r for r in results if r["script"] and "heart" in (r.get("topic") or "").lower() and "heat" not in (r.get("topic") or "").lower()), None)
    if heart_result and heart_result["script"]:
        print("\n--- Sample whiteboard (heart scenario) ---")
        print(json.dumps(heart_result["script"], indent=2)[:2000])
        print("...")

    sys.exit(0 if passed_count == len(results) else 1)


if __name__ == "__main__":
    asyncio.run(main())
