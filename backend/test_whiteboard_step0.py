"""Debug: generate one whiteboard for 'heart functionality' and print step 0 in full."""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from agents.whiteboard_agent import generate_whiteboard


async def main():
    if not os.getenv("OPENAI_API_KEY"):
        print("Need OPENAI_API_KEY in .env")
        return
    q = "Explain the functionality of the human heart."
    script = await generate_whiteboard(student_question=q, expected_sentence_count=4, intent="explain")
    if not script:
        print("No whiteboard returned")
        return
    print("Topic:", script.get("topic"))
    print("Steps count:", len(script.get("steps", [])))
    step0 = script.get("steps", [{}])[0] if script.get("steps") else None
    if not step0:
        print("No step 0")
        return
    print("\nStep 0 (sentence_index=%s):" % step0.get("sentence_index"))
    elements = step0.get("elements") or []
    print("Elements count:", len(elements))
    for i, el in enumerate(elements):
        print("  [%d] kind=%s" % (i, el.get("kind")))
        if el.get("kind") == "text":
            print("       text=%r x=%s y=%s size=%s" % (el.get("text"), el.get("x"), el.get("y"), el.get("size")))
        elif el.get("kind") == "step_label":
            print("       number=%s text=%r" % (el.get("number"), el.get("text")))
        else:
            print("       %s" % json.dumps(el)[:80])
    if not elements:
        print("  >>> STEP 0 HAS NO ELEMENTS - key points missing!")
    print("\nFull step 0:", json.dumps(step0, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
