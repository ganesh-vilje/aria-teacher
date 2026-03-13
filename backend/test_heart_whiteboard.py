"""
Test: run orchestrator with "Explain the functionality of the heart using the whiteboard"
and print every chunk (speech, __METADATA__, __WHITEBOARD__) to see exact behavior.
Run from backend: python test_heart_whiteboard.py
"""
import asyncio
import json
import os
import sys

# Ensure backend is on path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))

from agents.orchestrator import run_orchestrator_stream
from agents.whiteboard_agent import should_show_whiteboard, _whiteboard_type


async def main():
    question = "Explain the functionality of the heart using the whiteboard"
    student_context = {
        "name": "Test Student",
        "grade_level": "middle_school",
        "weak_topics": [],
        "recent_topics": [],
    }
    history = []

    # Pre-check: would whiteboard be shown?
    show = should_show_whiteboard(question, "explain")
    wb_type = _whiteboard_type(question)
    print("=== Pre-check ===")
    print(f"should_show_whiteboard(question, 'explain'): {show}")
    print(f"_whiteboard_type(question): {wb_type!r}")
    print()

    print("=== Orchestrator stream output (every chunk) ===")
    sentences = []
    async for chunk in run_orchestrator_stream(
        student_input=question,
        student_context=student_context,
        conversation_history=history,
        session_id="test-session",
        pending_quiz_question="",
        rag_context="",
        interruption_context=None,
    ):
        if chunk.startswith("__METADATA__:"):
            print(f"[METADATA] {chunk}")
        elif chunk.startswith("__WHITEBOARD__:"):
            wb_str = chunk.replace("__WHITEBOARD__:", "")
            try:
                wb = json.loads(wb_str)
                print(f"[WHITEBOARD] topic={wb.get('topic')!r}, steps={len(wb.get('steps', []))}")
                print(f"[WHITEBOARD] full JSON (first 500 chars): {json.dumps(wb)[:500]}...")
            except Exception as e:
                print(f"[WHITEBOARD] raw (parse error {e}): {wb_str[:300]}...")
        else:
            sentences.append(chunk)
            print(f"[SPEECH] {chunk!r}")

    print()
    print("=== Full spoken response ===")
    print(" ".join(sentences))
    print()
    print("=== Done ===")


if __name__ == "__main__":
    asyncio.run(main())
