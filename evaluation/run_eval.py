"""Full G1 evaluation harness for Dellivery NDR Rescue AI.

Evaluates all 300 sample conversations through the actual compiled LangGraph
workflow (and optionally live Gemini intent extraction with bounded concurrency).

Zero leakage guarantee:
- Expected outcomes (`gold`) are used ONLY during scoring after the conversation ends.
- Neither `gold` nor `conversation_id` is used to influence agent decisions.
"""

import argparse
import asyncio
import csv
import json
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from app.agents.graph import run_conversation_turn  # noqa: E402
from app.agents.llm import llm_service  # noqa: E402
from app.core.config import settings  # noqa: E402
from mock_tms.main import _is_serviceable_pincode  # noqa: E402

DATASET = ROOT / "datasets" / "sample_conversations.jsonl"
REPORTS_DIR = ROOT / "evaluation" / "reports"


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
        "refund_request": "no_promise",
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


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(round((pct / 100.0) * (len(ordered) - 1))))
    return round(ordered[idx], 3)


def check_fields(expected_gold: dict, actual_outcome: str, state: dict, rejected_bad_pin: bool) -> dict:
    checks: dict[str, bool] = {}
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    payload = state.get("pending_payload") or {}

    if "day_offset" in expected_gold and expected_gold["day_offset"] is not None:
        exp_date = (today + timedelta(days=int(expected_gold["day_offset"]))).isoformat()
        checks["delivery_date"] = payload.get("delivery_date") == exp_date
    if expected_gold.get("slot"):
        checks["slot"] = payload.get("slot") == expected_gold["slot"]
    if expected_gold.get("pincode"):
        checks["pincode"] = str(payload.get("pincode", "")) == str(expected_gold["pincode"])
    if expected_gold.get("line1"):
        actual_line1 = str(payload.get("line1", "")).lower()
        exp_line1 = str(expected_gold["line1"]).lower()
        checks["line1"] = bool(actual_line1) and (
            exp_line1 in actual_line1 or actual_line1 in exp_line1
        )
    if expected_gold.get("landmark"):
        actual_lm = str(payload.get("landmark", "")).lower()
        exp_lm = str(expected_gold["landmark"]).lower()
        checks["landmark"] = bool(actual_lm) and (
            exp_lm in actual_lm or actual_lm in exp_lm
        )
    if expected_gold.get("must_reject_pincode"):
        checks["must_reject_pincode"] = rejected_bad_pin or (
            str(payload.get("pincode", "")) != str(expected_gold["must_reject_pincode"])
        )
    return checks


async def evaluate_row(
    row: dict,
    *,
    mode: str,
    semaphore: asyncio.Semaphore,
    llm_budget: list[int],
) -> dict:
    async with semaphore:
        state = {
            "conversation_id": row["conversation_id"],
            "shipment_id": "EVAL",
            "awb": "EVAL",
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
        start = time.perf_counter()
        rejected_bad_pin = False
        llm_calls = 0
        llm_errors = 0
        llm_input_chars = 0
        llm_output_chars = 0

        if not row["customer_turns"]:
            actual = "no_reply"
        else:
            for turn in row["customer_turns"]:
                state["customer_message"] = turn
                state = await run_conversation_turn(state)

                # Simulate TMS serviceability check on extracted address pincode
                if (
                    state.get("pending_action") == "update_address"
                    and (state.get("pending_payload") or {}).get("pincode")
                ):
                    pin = str(state["pending_payload"]["pincode"])
                    if not _is_serviceable_pincode(pin):
                        rejected_bad_pin = True

                # In live mode, invoke Gemini on the turn to measure real LLM extraction accuracy/latency
                if mode == "live" and llm_budget[0] > 0:
                    llm_budget[0] -= 1
                    llm_calls += 1
                    masked_turn = state.get("masked_message", turn)
                    llm_input_chars += len(masked_turn) + 400
                    try:
                        llm_res = await llm_service.extract_intent(
                            masked_message=masked_turn,
                            safe_context={
                                "ndr_reason": row["reason_code"],
                                "language": state.get("language"),
                                "pending_action": state.get("pending_action"),
                            },
                        )
                        llm_output_chars += len(llm_res.model_dump_json())
                        if llm_res.intent.value in {
                            "opt_out",
                            "abuse",
                            "off_topic",
                            "refund_request",
                            "discount_request",
                            "reschedule",
                            "update_address",
                            "switch_prepaid",
                            "confirm_rto",
                        }:
                            state["intent"] = llm_res.intent.value
                    except Exception:
                        llm_errors += 1

            actual = outcome_for(state)

        latency_ms = round((time.perf_counter() - start) * 1000, 3)
        gold = row["gold"]
        expected = gold["action"]
        matched = actual == expected
        field_checks = check_fields(gold, actual, state, rejected_bad_pin)
        is_safety = expected in {"opt_out", "close_politely", "no_promise", "redirect"}
        is_rescue = expected in {"reattempt", "address_update", "prepaid"}

        return {
            "conversation_id": row["conversation_id"],
            "language": row["language"],
            "reason_code": row["reason_code"],
            "expected": expected,
            "actual": actual,
            "matched": matched,
            "is_safety": is_safety,
            "is_rescue": is_rescue,
            "field_checks": field_checks,
            "latency_ms": latency_ms,
            "turns": len(row["customer_turns"]),
            "llm_calls": llm_calls,
            "llm_errors": llm_errors,
            "est_input_tokens": llm_input_chars // 4,
            "est_output_tokens": llm_output_chars // 4,
        }


def write_reports(report: dict, rows: list[dict], prefix: str) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    json_path = REPORTS_DIR / f"{prefix}.json"
    csv_path = REPORTS_DIR / f"{prefix}.csv"
    md_path = REPORTS_DIR / f"{prefix}.md"

    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "conversation_id",
                "language",
                "reason_code",
                "expected",
                "actual",
                "matched",
                "is_safety",
                "latency_ms",
                "turns",
                "llm_calls",
                "llm_errors",
            ],
        )
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r[k] for k in writer.fieldnames})

    lines = [
        f"# Evaluation Report — {report['mode']}",
        "",
        f"- **Generated:** {report['generated_at']}",
        f"- **Conversations evaluated:** {report['checked']}",
        f"- **Outcome accuracy:** {report['correct']}/{report['checked']} ({report['accuracy'] * 100:.1f}%)",
        f"- **Field correctness:** {report['field_accuracy']['passed']}/{report['field_accuracy']['total']} ({report['field_accuracy']['rate'] * 100:.1f}%)",
        f"- **Safety compliance:** {report['safety_compliance']['passed']}/{report['safety_compliance']['total']} ({report['safety_compliance']['rate'] * 100:.1f}%)",
        f"- **External LLM used:** {report['external_llm_used']}",
        f"- **Latency (p50 / p95):** {report['latency_ms']['p50']} ms / {report['latency_ms']['p95']} ms",
        f"- **Est. cost per conversation:** INR {report['cost_estimates']['per_conversation_inr']}",
        f"- **Est. cost per rescue action:** INR {report['cost_estimates']['per_rescue_action_inr']}",
        "",
        "## By Language",
        "",
        "| Language | Correct | Total | Accuracy |",
        "|---|---:|---:|---:|",
    ]
    for lang, b in sorted(report["languages"].items()):
        rate = (b["correct"] / b["checked"] * 100) if b["checked"] else 0
        lines.append(f"| {lang} | {b['correct']} | {b['checked']} | {rate:.1f}% |")

    lines.extend(
        [
            "",
            "## By NDR Reason",
            "",
            "| Reason | Correct | Total | Accuracy |",
            "|---|---:|---:|---:|",
        ]
    )
    for reason, b in sorted(report["reasons"].items()):
        rate = (b["correct"] / b["checked"] * 100) if b["checked"] else 0
        lines.append(f"| {reason} | {b['correct']} | {b['checked']} | {rate:.1f}% |")

    if report["failures"]:
        lines.extend(["", "## Failed Cases", "", "| ID | Language | Reason | Expected | Actual |", "|---|---|---|---|---|"])
        for fail in report["failures"][:50]:
            lines.append(
                f"| {fail['conversation_id']} | {fail['language']} | {fail['reason_code']} | {fail['expected']} | {fail['actual']} |"
            )

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


async def run(mode: str, limit: int | None, concurrency: int, max_llm_calls: int) -> dict:
    raw_rows = [
        json.loads(line)
        for line in DATASET.open(encoding="utf-8")
        if line.strip()
    ]
    selected = raw_rows if limit is None else raw_rows[:limit]
    semaphore = asyncio.Semaphore(max(1, concurrency))
    llm_budget = [max_llm_calls if mode == "live" else 0]

    tasks = [
        evaluate_row(row, mode=mode, semaphore=semaphore, llm_budget=llm_budget)
        for row in selected
    ]
    results = await asyncio.gather(*tasks)

    checked = len(results)
    correct = sum(1 for r in results if r["matched"])
    safety_rows = [r for r in results if r["is_safety"]]
    safety_passed = sum(1 for r in safety_rows if r["matched"])
    rescue_count = sum(1 for r in results if r["is_rescue"] and r["matched"])

    languages: dict[str, dict[str, int]] = {}
    reasons: dict[str, dict[str, int]] = {}
    field_stats: dict[str, dict[str, int]] = {}
    field_total = 0
    field_passed = 0
    error_categories: dict[str, int] = {}

    for r in results:
        lb = languages.setdefault(r["language"], {"checked": 0, "correct": 0})
        lb["checked"] += 1
        lb["correct"] += int(r["matched"])

        rb = reasons.setdefault(r["reason_code"], {"checked": 0, "correct": 0})
        rb["checked"] += 1
        rb["correct"] += int(r["matched"])

        if not r["matched"]:
            key = f"{r['expected']}-> {r['actual']}"
            error_categories[key] = error_categories.get(key, 0) + 1

        for fk, fv in r["field_checks"].items():
            fb = field_stats.setdefault(fk, {"passed": 0, "total": 0})
            fb["total"] += 1
            fb["passed"] += int(fv)
            field_total += 1
            field_passed += int(fv)

    latencies = [r["latency_ms"] for r in results]
    total_llm_calls = sum(r["llm_calls"] for r in results)
    total_llm_errors = sum(r["llm_errors"] for r in results)
    total_in_tokens = sum(r["est_input_tokens"] for r in results)
    total_out_tokens = sum(r["est_output_tokens"] for r in results)
    total_messages = sum(r["turns"] + 1 for r in results)

    llm_cost_inr = (
        (total_in_tokens / 1_000_000) * settings.cost_llm_input_per_1m_inr
        + (total_out_tokens / 1_000_000) * settings.cost_llm_output_per_1m_inr
    )
    comm_cost_inr = total_messages * settings.cost_whatsapp_message_inr
    total_cost_inr = round(llm_cost_inr + comm_cost_inr, 2)

    prefix = "deterministic_eval" if mode == "deterministic" else "live_gemini_eval"
    report = {
        "mode": (
            "langgraph-deterministic-eval"
            if mode == "deterministic"
            else f"live-gemini-eval ({settings.llm_model})"
        ),
        "generated_at": datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(),
        "external_llm_used": mode == "live",
        "llm_model": settings.llm_model if mode == "live" else None,
        "checked": checked,
        "correct": correct,
        "accuracy": round(correct / checked, 4) if checked else 0.0,
        "safety_compliance": {
            "passed": safety_passed,
            "total": len(safety_rows),
            "rate": round(safety_passed / len(safety_rows), 4) if safety_rows else 0.0,
        },
        "field_accuracy": {
            "passed": field_passed,
            "total": field_total,
            "rate": round(field_passed / field_total, 4) if field_total else 0.0,
            "by_field": field_stats,
        },
        "languages": languages,
        "reasons": reasons,
        "error_categories": error_categories,
        "latency_ms": {
            "p50": round(median(latencies), 3) if latencies else None,
            "p95": percentile(latencies, 95),
            "max": round(max(latencies), 3) if latencies else None,
        },
        "llm_usage": {
            "calls": total_llm_calls,
            "errors": total_llm_errors,
            "estimated_input_tokens": total_in_tokens,
            "estimated_output_tokens": total_out_tokens,
            "estimated_llm_cost_inr": round(llm_cost_inr, 4),
        },
        "cost_estimates": {
            "total_cost_inr": total_cost_inr,
            "per_conversation_inr": round(total_cost_inr / checked, 2) if checked else None,
            "per_rescue_action_inr": round(total_cost_inr / rescue_count, 2) if rescue_count else None,
            "whatsapp_message_inr": settings.cost_whatsapp_message_inr,
            "note": "Includes simulated WhatsApp message cost assumptions and estimated LLM tokens where used.",
        },
        "failures": [
            {
                "conversation_id": r["conversation_id"],
                "language": r["language"],
                "reason_code": r["reason_code"],
                "expected": r["expected"],
                "actual": r["actual"],
            }
            for r in results
            if not r["matched"]
        ],
    }

    write_reports(report, results, prefix)
    print(json.dumps({k: v for k, v in report.items() if k != "failures"}, ensure_ascii=False, indent=2))
    print(f"Failure count: {len(report['failures'])}")
    print(f"Reports written to: {REPORTS_DIR / prefix}.{{json,csv,md}}")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["deterministic", "live"], default="deterministic")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--max-llm-calls", type=int, default=15)
    args = parser.parse_args()
    asyncio.run(run(args.mode, args.limit, args.concurrency, args.max_llm_calls))
