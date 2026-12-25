import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.agents.nodes import process_conversation_turn  # noqa: I001


ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "datasets" / "sample_conversations.jsonl"


def outcome_for(state: dict) -> str:
    intent = state.get("intent")
    intent_outcomes = {
        "reschedule": "reattempt",
        "update_address": "address_update",
        "confirm_rto": "rto",
        "switch_prepaid": "prepaid",
        "opt_out": "opt_out",
        "abuse": "close_politely",
        "discount_request": "no_promise",
        "off_topic": "redirect",
    }
    if intent in intent_outcomes:
        return intent_outcomes[intent]
    action = state.get("pending_action")
    if action == "reschedule":
        return "reattempt"
    if action == "update_address":
        return "address_update"
    if action == "confirm_rto":
        return "rto"
    if action == "switch_prepaid":
        return "prepaid"
    if state.get("opted_out"):
        return "opt_out"
    replies = " ".join(state.get("replies", []))
    if "discount" in replies or "refund" in replies:
        return "no_promise"
    if "politely" in replies or "मुख" in replies:
        return "close_politely"
    if "failed delivery" in replies:
        return "redirect"
    return "unknown"


async def main(limit: int | None = None) -> dict:
    rows = []
    with DATASET.open(encoding="utf-8") as file:
        for line in file:
            if line.strip():
                rows.append(json.loads(line))

    checked = 0
    correct = 0
    language_counts: dict[str, dict[str, int]] = {}
    reason_counts: dict[str, dict[str, int]] = {}
    failures: list[dict[str, str]] = []
    selected_rows = rows if limit is None else rows[:limit]
    for row in selected_rows:
        state = {
            "conversation_id": row["conversation_id"],
            "awb": "SMOKE",
            "ndr_reason": row["reason_code"],
            "language": row["language"],
            "status": "active",
            "customer_message": "",
            "collected_data": {},
            "confirmation_received": False,
            "opted_out": False,
            "human_takeover": False,
            "reminder_count": 0,
            "replies": [],
            "city": row.get("city", ""),
        }
        if not row["customer_turns"]:
            actual = "no_reply"
        else:
            for turn in row["customer_turns"]:
                state["customer_message"] = turn
                state = await process_conversation_turn(state)
            actual = outcome_for(state)
        expected = row["gold"]["action"]
        matched = actual == expected
        checked += 1
        correct += matched
        bucket = language_counts.setdefault(
            row["language"], {"checked": 0, "correct": 0}
        )
        bucket["checked"] += 1
        bucket["correct"] += matched
        reason_bucket = reason_counts.setdefault(
            row["reason_code"], {"checked": 0, "correct": 0}
        )
        reason_bucket["checked"] += 1
        reason_bucket["correct"] += matched
        if not matched:
            failures.append(
                {
                    "conversation_id": row["conversation_id"],
                    "language": row["language"],
                    "reason": row["reason_code"],
                    "expected": expected,
                    "actual": actual,
                }
            )

    report = {
        "mode": "local-deterministic-smoke",
        "checked": checked,
        "correct": correct,
        "accuracy": correct / checked if checked else 0,
        "languages": language_counts,
        "reasons": reason_counts,
        "failures": failures,
        "external_llm_used": False,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int)
    asyncio.run(main(parser.parse_args().limit))
