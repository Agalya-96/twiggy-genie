
import json
from datetime import datetime, timezone

from app.eval_cases import EVAL_CASES

import asyncio
from app.gemini_mcp_agent import run_evaluation_case

def create_eval_report():
    """Create an initial evaluation report."""

    results = []

    for case in EVAL_CASES:
        results.append({
            "id": case["id"],
            "category": case["category"],
            "prompt": case["prompt"],
            "expected": case["expected"],
            "status": "PENDING",
            "actual_response": None,
            "tool_calls": [],
            "latency_seconds": 0,
        })

    report = {
        "project": "Twiggy Genie",
        "total_cases": len(results),
        "passed": 0,
        "failed": 0,
        "pending": len(results),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "results": results,
    }

    return report



async def main():
    report = create_eval_report()

    # Start with E01 only.
    test_case = EVAL_CASES[1]

    print("\nRunning evaluation:", test_case["id"])
    print("Prompt:", test_case["prompt"])

    result = await run_evaluation_case(test_case)

    report["results"][0] = result
    report["pending"] -= 1

    with open("eval_report.json", "w", encoding="utf-8") as file:
        json.dump(report, file, indent=4, ensure_ascii=False)

    print("\nEvaluation result")
    print("-----------------")
    print("Test ID:", result["id"])
    print("Status:", result["status"])
    print("Tool calls:", result["tool_call_count"])
    print("Latency:", result["latency_seconds"], "seconds")
    print("\nAgent response:")
    print(result["actual_response"])

    print("\nReport saved to eval_report.json")


if __name__ == "__main__":
    asyncio.run(main())

