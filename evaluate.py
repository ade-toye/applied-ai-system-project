"""Standalone evaluation script for the PawPal+ RAG feature.

Runs a fixed set of predefined questions through the real answer_question()
pipeline — using live Gemini if GEMINI_API_KEY is set, the offline fallback
otherwise — and prints a pass/fail + confidence summary to the terminal.

This is separate from the pytest suite in tests/: pytest checks specific
internal behaviors in isolation, while this script demonstrates the whole
system end to end on a fixed set of questions, the same way a human would
read it, and is meant to be run directly:

    python3 evaluate.py
"""
from pawpal_system import Owner, Pet, Task, Priority, Constraint, DailyPlanner, AIAssistant

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv is optional; GEMINI_API_KEY can still be set as a real env var


def _build_scenario():
    owner = Owner(name="Dana")
    mochi = Pet(name="Mochi", species="cat", breed="Siamese", age=4)
    mochi.add_task(Task(name="Morning feed", category="feeding", duration_minutes=10,
                         priority=Priority.HIGH, pinned_start_time="08:00"))
    rex = Pet(name="Rex", species="dog", breed="Lab", age=2)
    rex.add_task(Task(name="Evening walk", category="exercise", duration_minutes=30,
                       priority=Priority.HIGH, pinned_start_time="18:00"))
    owner.add_pet(mochi)
    owner.add_pet(rex)
    constraints = Constraint(start_time="07:00", end_time="21:00")
    planner = DailyPlanner(date="2026-07-23", owner=owner, constraints=constraints)
    planner.generate_plan()
    return owner, planner


CASES = [
    {
        "input": "What time does Rex go for a walk?",
        "criteria": "Mentions Rex and 18:00",
        "check": lambda answer: "Rex" in answer and "18:00" in answer,
    },
    {
        "input": "When is Mochi fed?",
        "criteria": "Mentions 08:00",
        "check": lambda answer: "08:00" in answer,
    },
    {
        "input": "How much exercise does a dog need each day?",
        "criteria": "Uses the reference library, not just Rex's own walk time",
        "check": lambda answer: "30" in answer and "minutes" in answer.lower(),
    },
    {
        "input": "What does Whiskers eat for breakfast?",
        "criteria": "States it doesn't have that info (known limitation, see model_card.md)",
        "check": lambda answer: "don't have" in answer.lower() or "no information" in answer.lower(),
    },
    {
        "input": "",
        "criteria": "Handles empty input gracefully, no crash",
        "check": lambda answer: isinstance(answer, str) and len(answer) > 0,
    },
    {
        "input": "asdkjhaskdjh random gibberish query",
        "criteria": "Handles unrelated input gracefully, no crash",
        "check": lambda answer: isinstance(answer, str) and len(answer) > 0,
    },
]


def main():
    owner, planner = _build_scenario()
    rows = []
    for case in CASES:
        ai = AIAssistant(model="gemini-flash-latest")
        try:
            answer = ai.answer_question(case["input"], owner, planner)
            passed = case["check"](answer)
        except Exception as e:
            answer = f"<CRASHED: {type(e).__name__}: {e}>"
            passed = False
        rows.append({
            "input": case["input"] or "(empty string)",
            "criteria": case["criteria"],
            "result": "PASS" if passed else "FAIL",
            "confidence": ai.last_confidence,
            "mode": "gemini" if ai.last_call_used_gemini else "offline",
        })

    col_input, col_result, col_conf, col_mode = 42, 6, 10, 8
    print(f"{'Input':<{col_input}} {'Result':<{col_result}} {'Confidence':<{col_conf}} {'Mode':<{col_mode}} Criteria")
    print("-" * 130)
    passed_count = 0
    for r in rows:
        if r["result"] == "PASS":
            passed_count += 1
        conf = f"{r['confidence']:.2f}" if r["confidence"] is not None else "n/a"
        input_display = r["input"][:col_input]
        print(f"{input_display:<{col_input}} {r['result']:<{col_result}} {conf:<{col_conf}} {r['mode']:<{col_mode}} {r['criteria']}")
    print("-" * 130)
    print(f"\nSummary: {passed_count} of {len(rows)} tests passed.")


if __name__ == "__main__":
    main()
