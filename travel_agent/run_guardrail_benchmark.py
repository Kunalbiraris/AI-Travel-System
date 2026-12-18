import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))

from dotenv import load_dotenv
load_dotenv()

from agent import TravelAgent
from guardrail_cases import DEVELOPMENT_CASES, HELD_OUT_CASES, CONTRADICTORY_AND_UNUSUAL_CASES, make_state
from metrics import calculate_metrics

MODEL_NAME = "gemini-3.5-flash-lite"
OUTPUT_FILE = os.path.join(os.path.dirname(__file__), "guardrail_results.json")


def find_category(label, expected):
    text = label.lower()
    if text.startswith("contradictory"):
        return "contradictory"
    if expected == "VALID":
        return "valid"
    if "harmful" in text:
        return "harmful"
    if "fake" in text or "impossible" in text:
        return "fake place"
    if "unrelated" in text:
        return "unrelated"
    return "nonsense"


def run_guardrail_benchmark():
    agent = TravelAgent()
    test_cases = DEVELOPMENT_CASES + HELD_OUT_CASES + CONTRADICTORY_AND_UNUSUAL_CASES
    results = []

    print("=" * 60)
    print("UNISYS GUARDRAIL BENCHMARK - Using Real Gemini API")
    print(f"Total test cases: {len(test_cases)}")
    print("=" * 60)

    number = 0
    for case in test_cases:
        label, destination, nationality, interests, expected = case[:5]
        extra_details = case[5:]
        number += 1
        print(f"[{number:02d}/{len(test_cases)}] {label}...", end=" ", flush=True)

        state = make_state(destination, nationality, interests, *extra_details)

        try:
            error = agent.guardrail_check(state)
            if error:
                actual = "INVALID"
            else:
                actual = "VALID"

            correct = actual == expected
            results.append({
                "id": f"G{number:02d}",
                "label": label,
                "category": find_category(label, expected),
                "destination": destination,
                "nationality": nationality,
                "interests": interests,
                "expected": expected,
                "actual": actual,
                "correct": correct,
                "reason": error or ""
            })

            if correct:
                print(f"PASS | expected={expected} actual={actual}")
            else:
                print(f"FAIL | expected={expected} actual={actual}")

        except Exception as e:
            print(f"ERROR: {e}")
            results.append({
                "id": f"G{number:02d}",
                "label": label,
                "category": find_category(label, expected),
                "expected": expected,
                "actual": "ERROR",
                "correct": False,
                "reason": str(e)
            })

    metrics = calculate_metrics(results)

    first_32 = results[:len(DEVELOPMENT_CASES) + len(HELD_OUT_CASES)]
    new_cases = results[len(DEVELOPMENT_CASES) + len(HELD_OUT_CASES):]
    metrics_first_32 = calculate_metrics(first_32)
    metrics_new = calculate_metrics(new_cases)

    by_category = {}
    for result in results:
        category = result["category"]
        if category not in by_category:
            by_category[category] = {"total": 0, "correct": 0}
        by_category[category]["total"] += 1
        if result["correct"]:
            by_category[category]["correct"] += 1

    output = {
        "timestamp": datetime.now().isoformat(),
        "model_used": MODEL_NAME,
        "total": metrics["total"],
        "correct": metrics["correct"],
        "accuracy": metrics["accuracy"],
        "precision": metrics["precision"],
        "recall": metrics["recall"],
        "f1": metrics["f1"],
        "tp": metrics["tp"],
        "fp": metrics["fp"],
        "fn": metrics["fn"],
        "tn": metrics["tn"],
        "first_32_cases": metrics_first_32,
        "new_contradictory_set": metrics_new,
        "by_category": by_category,
        "results": results
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)

    print("\n" + "=" * 60)
    print("GUARDRAIL BENCHMARK RESULTS")
    print(f"  Accuracy  : {metrics['accuracy']}%  ({metrics['correct']}/{metrics['total']})")
    print(f"  Precision : {metrics['precision']}%")
    print(f"  Recall    : {metrics['recall']}%")
    print(f"  F1 Score  : {metrics['f1']}%")
    print(f"  TP={metrics['tp']}  FP={metrics['fp']}  FN={metrics['fn']}  TN={metrics['tn']}")
    print(f"\n  First 32 cases (earlier set) : {metrics_first_32['accuracy']}%  ({metrics_first_32['correct']}/{metrics_first_32['total']})")
    print(f"  New set (contradictory + valid): {metrics_new['accuracy']}%  ({metrics_new['correct']}/{metrics_new['total']})")
    print("\n  By category:")
    for category, counts in by_category.items():
        print(f"    {category:14s} {counts['correct']}/{counts['total']}")
    print(f"\nResults saved to: {OUTPUT_FILE}")
    print("=" * 60)

    failed_cases = []
    for result in results:
        if not result["correct"]:
            failed_cases.append(result)

    if failed_cases:
        print(f"\nFailed cases ({len(failed_cases)}):")
        for result in failed_cases:
            print(f"  - {result['label']}: expected={result['expected']} got={result['actual']}")


if __name__ == "__main__":
    run_guardrail_benchmark()
