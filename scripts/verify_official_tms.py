"""Run an explicitly authorized, sanitized verification against the official sandbox."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import sys
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse
from zoneinfo import ZoneInfo

import httpx

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.core.config import settings
from app.integrations.tms_client import TMSClient, TMSContractError

STATE_PATH = ROOT_DIR / ".official-tms-verification-state.json"


def _idempotency_key(run_id: str, operation: str) -> str:
    return hashlib.sha256(f"{run_id}:{operation}".encode()).hexdigest()


def _load_run_state(new_run: bool) -> dict[str, str]:
    if new_run or not STATE_PATH.exists():
        state = {
            "run_id": str(uuid.uuid4()),
            "reattempt_date": _reattempt_date(),
        }
        STATE_PATH.write_text(
            json.dumps(state, indent=2) + "\n",
            encoding="utf-8",
        )
        return state

    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        state = {
            "run_id": str(uuid.UUID(state["run_id"])),
            "reattempt_date": date.fromisoformat(state["reattempt_date"]).isoformat(),
        }
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError(
            "Verification state is invalid; inspect it or pass --new-run"
        ) from exc
    return state


def _today_ist() -> date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def _reattempt_date(today: date | None = None) -> str:
    today = today or _today_ist()
    for offset in range(4):
        candidate = today + timedelta(days=offset)
        if candidate.weekday() != 6:
            return candidate.isoformat()
    raise RuntimeError("No valid reattempt date found in the allowed window")


def _response_shape(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "top_level_keys": sorted(payload),
        "field_types": {
            key: type(value).__name__ for key, value in sorted(payload.items())
        },
    }


def _error_shape(exc: Exception) -> dict[str, Any]:
    result: dict[str, Any] = {"error_type": type(exc).__name__}
    if isinstance(exc, httpx.HTTPStatusError):
        result["http_status"] = exc.response.status_code
    elif isinstance(getattr(exc, "status_code", None), int):
        result["http_status"] = exc.status_code
    return result


def _configured_base_url() -> str:
    base_url = settings.dellivery_tms_base_url.strip().rstrip("/")
    parsed = urlparse(base_url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(
            "Set DELLIVERY_TMS_BASE_URL to the owner-confirmed HTTPS sandbox URL"
        )
    return base_url


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--allow-writes",
        action="store_true",
        help="Permit synthetic NDR creation and isolated test actions.",
    )
    parser.add_argument(
        "--new-run",
        action="store_true",
        help="Create fresh persistent idempotency keys for a new synthetic run.",
    )
    parser.add_argument(
        "--create-tenant",
        action="store_true",
        help="Also call the tenant-creation endpoint; response values are never printed.",
    )
    parser.add_argument(
        "--webhook-url",
        help="Optional public HTTPS callback URL to register.",
    )
    parser.add_argument(
        "--pincode",
        default="560001",
        help="Synthetic serviceability probe (default: 560001).",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=50,
        help="Maximum pages per NDR status; an unfinished walk is marked BLOCKED.",
    )
    args = parser.parse_args()
    if args.max_pages < 1:
        parser.error("--max-pages must be positive")
    if (args.new_run or args.create_tenant or args.webhook_url) and not args.allow_writes:
        parser.error("these options require --allow-writes")
    if args.webhook_url:
        parsed = urlparse(args.webhook_url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.fragment
        ):
            parser.error("--webhook-url must be an absolute HTTPS URL")
    if not re.fullmatch(r"[1-9][0-9]{5}", args.pincode):
        parser.error("--pincode must be a six-digit Indian pincode")
    return args


async def _list_all_pages(
    client: TMSClient,
    status: str,
    max_pages: int,
) -> tuple[int, int, str | None, dict[str, Any]]:
    page = 1
    pages = 0
    item_count = 0
    first_awb: str | None = None

    while pages < max_pages:
        result = await client.request(
            "GET",
            "/v1/ndr",
            params={"status": status, "page": page, "per_page": 50},
        )
        shape = _response_shape(result)
        items = result.get("items")
        next_page = result.get("next_page")
        if not isinstance(items, list) or "next_page" not in result:
            raise TMSContractError(
                f"NDR {status} response has an unexpected shape: {shape}"
            )
        if any(not isinstance(item, dict) for item in items):
            raise TMSContractError(
                f"NDR {status} items are not objects: {shape}"
            )
        if first_awb is None:
            first_awb = next(
                (
                    item.get("awb")
                    for item in items
                    if isinstance(item.get("awb"), str) and item["awb"]
                ),
                None,
            )

        pages += 1
        item_count += len(items)
        if next_page is None:
            return pages, item_count, first_awb, shape
        if (
            isinstance(next_page, bool)
            or not isinstance(next_page, (int, str))
            or not str(next_page).isdigit()
            or int(next_page) <= page
        ):
            raise TMSContractError(
                f"NDR {status} next_page is invalid: {shape}"
            )
        page = int(next_page)

    raise TMSContractError(
        f"NDR {status} pagination exceeded --max-pages={max_pages}"
    )


async def _synthetic_awb(
    client: TMSClient,
    run_id: str,
    action: str,
) -> tuple[str | None, dict[str, Any]]:
    result = await client.create_sandbox_ndr(
        reason_code="ADDRESS_ISSUE",
        language="en",
        customer_name="Dellivery Sandbox Verification",
        idempotency_key=_idempotency_key(run_id, f"ndr-{action}"),
    )
    shape = _response_shape(result)
    awb = result.get("awb")
    if not isinstance(awb, str) or not awb:
        return None, shape
    return awb, shape


async def _shipment_snapshot(
    client: TMSClient,
    awb: str,
) -> tuple[dict[str, Any], list[Any]]:
    shipment = await client.request(
        "GET",
        f"/v1/shipments/{quote(awb, safe='')}",
    )
    shape = _response_shape(shipment)
    if not isinstance(shipment.get("status"), str) or not shipment["status"]:
        raise TMSContractError(
            f"Shipment response has no top-level status string: {shape}"
        )
    timeline = shipment.get("timeline")
    if not isinstance(timeline, list):
        raise TMSContractError(
            f"Shipment response has no top-level timeline array: {shape}"
        )
    return shipment, timeline


async def verify(args: argparse.Namespace, report: dict[str, Any]) -> int:
    base_url = _configured_base_url()
    state = _load_run_state(args.new_run)
    run_id = state["run_id"]
    reattempt_date = state["reattempt_date"]
    report.update(
        {
            "base_url": base_url,
            "run_id": run_id,
            "checks": {},
            "notes": [
            "Only synthetic customer data is used for writes.",
            "Credential values, AWBs, and raw response bodies are never printed.",
            ],
        }
    )
    status = 0

    settings.tms_provider = "dellivery"
    settings.dellivery_tms_base_url = base_url
    settings.tms_use_mock = False
    settings.tms_rate_limit = 30

    api_key = settings.tms_api_key
    if not api_key or not api_key.strip():
        raise ValueError(
            "Set TMS_API_KEY to an authorized sandbox tenant credential"
        )

    if args.create_tenant:
        name = f"ndr-verification-{run_id[:8]}"
        tenant = await TMSClient.create_sandbox_tenant(
            name,
            idempotency_key=_idempotency_key(run_id, "tenant-create"),
        )
        report["checks"]["POST /v1/sandbox/tenants"] = {
            "status": "VERIFIED LIVE",
            "response_shape": _response_shape(tenant.model_dump(mode="json")),
            "note": (
                "Response values, including any credential, were not displayed. "
                "New-tenant authentication must be verified after its actual "
                "response schema is reviewed and the key is configured locally."
            ),
        }

    client = TMSClient(api_key=api_key)
    if client.base_url != base_url:
        raise RuntimeError("Refusing to run: provider URL does not match configuration")

    try:
        first_open_awb: str | None = None
        for ndr_status in ("open", "closed"):
            pages, count, first_awb, shape = await _list_all_pages(
                client,
                ndr_status,
                args.max_pages,
            )
            report["checks"][f"GET /v1/ndr?status={ndr_status}"] = {
                "status": "VERIFIED LIVE",
                "pages_followed": pages,
                "items_seen": count,
                "terminal_next_page": None,
                "response_shape": shape,
            }
            if ndr_status == "open":
                first_open_awb = first_awb

        if first_open_awb:
            filtered = await client.list_ndr(
                status="open",
                page=1,
                per_page=50,
                awb=first_open_awb,
            )
            matched = any(
                isinstance(item, dict) and item.get("awb") == first_open_awb
                for item in filtered["items"]
            )
            report["checks"]["GET /v1/ndr?awb=<synthetic-or-sandbox-awb>"] = {
                "status": "VERIFIED LIVE" if matched else "BLOCKED",
                "matched": matched,
                "response_shape": _response_shape(filtered),
            }
            if not matched:
                status = 1
            shipment, timeline = await _shipment_snapshot(client, first_open_awb)
            report["checks"]["GET /v1/shipments/{awb}"] = {
                "status": "VERIFIED LIVE",
                "response_shape": _response_shape(shipment),
                "timeline_entries": len(timeline),
            }
        else:
            report["checks"]["GET /v1/shipments/{awb}"] = {
                "status": "BLOCKED",
                "reason": "No open shipment with a usable AWB was returned.",
            }

        pincode_result = await client.request(
            "GET",
            f"/v1/pincodes/{args.pincode}",
        )
        serviceable = pincode_result.get("serviceable")
        pincode_shape_ok = isinstance(serviceable, bool)
        report["checks"]["GET /v1/pincodes/{pincode}"] = {
            "status": "VERIFIED LIVE" if pincode_shape_ok else "BLOCKED",
            "response_shape": _response_shape(pincode_result),
            "serviceable": serviceable if pincode_shape_ok else None,
        }
        if not pincode_shape_ok:
            status = 1

        if args.allow_writes:
            if pincode_shape_ok and serviceable:
                actions: list[tuple[str, dict[str, Any]]] = [
                    (
                        "reschedule",
                        {
                            "delivery_date": reattempt_date,
                            "slot": "morning",
                            "note": "Synthetic integration verification",
                        },
                    ),
                    (
                        "update_address",
                        {
                            "line1": "42 Verification Road",
                            "landmark": "Near Verification Park",
                            "city": "Verification City",
                            "pincode": args.pincode,
                        },
                    ),
                    ("switch_prepaid", {"confirmed": True}),
                    ("confirm_rto", {"reason": "Synthetic verification only"}),
                    ("opt_out", {}),
                ]
            else:
                actions = [
                    ("reschedule", {
                        "delivery_date": reattempt_date,
                        "slot": "morning",
                        "note": "Synthetic integration verification",
                    }),
                    ("switch_prepaid", {"confirmed": True}),
                    ("confirm_rto", {"reason": "Synthetic verification only"}),
                    ("opt_out", {}),
                ]
                report["checks"]["POST /v1/shipments/{awb}/address"] = {
                    "status": "BLOCKED",
                    "reason": (
                        "Address test skipped because the pincode was not "
                        "confirmed serviceable."
                    ),
                }

            for action, payload in actions:
                awb, ndr_shape = await _synthetic_awb(client, run_id, action)
                create_name = "POST /v1/sandbox/ndr"
                if not awb:
                    report["checks"][f"{create_name} ({action})"] = {
                        "status": "BLOCKED",
                        "response_shape": ndr_shape,
                        "reason": "The response did not expose a top-level AWB.",
                    }
                    continue
                report["checks"][f"{create_name} ({action})"] = {
                    "status": "VERIFIED LIVE",
                    "response_shape": ndr_shape,
                }

                before, before_timeline = await _shipment_snapshot(client, awb)
                idempotency_key = _idempotency_key(run_id, f"action-{action}")
                await client.execute_action(
                    awb,
                    action,
                    payload,
                    idempotency_key=idempotency_key,
                )
                if action == "reschedule":
                    await client.execute_action(
                        awb,
                        action,
                        payload,
                        idempotency_key=idempotency_key,
                    )

                after, after_timeline = await _shipment_snapshot(client, awb)
                changed = len(after_timeline) > len(before_timeline)
                report["checks"][f"POST /v1/shipments/{{awb}}/{action}"] = {
                    "status": "VERIFIED LIVE",
                    "before_status": before["status"],
                    "after_status": after["status"],
                    "timeline_updated": changed,
                    "timeline_entries_before": len(before_timeline),
                    "timeline_entries_after": len(after_timeline),
                    "idempotency_replay_tested": action == "reschedule",
                }
                if not changed:
                    report["checks"][
                        f"GET /v1/shipments/{{awb}} timeline after {action}"
                    ] = {
                        "status": "BLOCKED",
                        "reason": "Timeline entry count did not increase after the write.",
                    }
                    status = 1

        if args.webhook_url:
            result = await client.register_webhook(args.webhook_url)
            report["checks"]["POST /v1/webhooks"] = {
                "status": "VERIFIED LIVE",
                "response_shape": _response_shape(result),
                "note": "Registration response values are intentionally omitted.",
            }
        else:
            report["checks"]["POST /v1/webhooks"] = {
                "status": "BLOCKED",
                "reason": "No public HTTPS callback URL was supplied.",
            }

        report["checks"]["429/5xx retry behavior"] = {
            "status": "NOT TRIGGERED",
            "note": "The client honors Retry-After and retries transient failures; "
            "a live failure was not intentionally induced.",
        }
        report["checks"]["tenant isolation"] = {
            "status": "BLOCKED",
            "reason": (
                "A second tenant credential cannot be used until the actual "
                "tenant-creation response schema is inspected."
            ),
        }
        report["checks"]["inbound webhook event processing"] = {
            "status": "BLOCKED",
            "reason": (
                "The official event envelope is not documented; the implemented "
                "ndr.created payload shape and delivery behavior require owner "
                "confirmation before live processing is claimed."
            ),
        }
    finally:
        await client.close()

    return status


async def _main() -> int:
    args = _parse_args()
    report: dict[str, Any] = {}
    exit_code = 0
    try:
        exit_code = await verify(args, report)
    except (httpx.HTTPError, TMSContractError, ValueError, RuntimeError) as exc:
        report.setdefault(
            "base_url", settings.dellivery_tms_base_url.strip().rstrip("/") or None
        )
        report["run_status"] = "BLOCKED"
        report["failure"] = _error_shape(exc)
        if isinstance(exc, TMSContractError):
            report["failure"]["detail"] = str(exc)
        exit_code = 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
