import asyncio
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from mock_tms.main import _is_serviceable_pincode
from mock_tms.store import TMSStore

from app.agents.graph import run_conversation_turn
from app.core.config import settings
from app.core.credentials import tenant_fingerprint
from app.core.session import create_session_token, verify_session_token
from app.main import app
from app.services.voice_adapter import voice_adapter


@pytest.mark.asyncio
async def test_compiled_langgraph_handles_tamil_and_hinglish_afternoon():
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    expected_date = (today + timedelta(days=1)).isoformat()

    ta_state = await run_conversation_turn(
        {
            "conversation_id": "g-ta",
            "shipment_id": "s-ta",
            "awb": "AWB-TA",
            "ndr_reason": "CUSTOMER_NOT_REACHABLE",
            "language": "ta",
            "status": "active",
            "customer_message": "நாளை மதியம் டெலிவரி செய்யுங்கள்",
            "collected_data": {},
            "confirmation_received": False,
            "opted_out": False,
            "human_takeover": False,
            "reminder_count": 0,
            "replies": [],
        }
    )
    assert ta_state["pending_action"] == "reschedule"
    assert ta_state["pending_payload"] == {
        "delivery_date": expected_date,
        "slot": "afternoon",
    }

    hinglish_state = await run_conversation_turn(
        {
            "conversation_id": "g-hi",
            "shipment_id": "s-hi",
            "awb": "AWB-HI",
            "ndr_reason": "CUSTOMER_NOT_REACHABLE",
            "language": "hinglish",
            "status": "active",
            "customer_message": "kal dopahar ko bhej do",
            "collected_data": {},
            "confirmation_received": False,
            "opted_out": False,
            "human_takeover": False,
            "reminder_count": 0,
            "replies": [],
        }
    )
    assert hinglish_state["pending_payload"] == {
        "delivery_date": expected_date,
        "slot": "afternoon",
    }


@pytest.mark.asyncio
async def test_compiled_langgraph_extracts_multilingual_landmarks():
    state = await run_conversation_turn(
        {
            "conversation_id": "g-lm",
            "shipment_id": "s-lm",
            "awb": "AWB-LM",
            "ndr_reason": "ADDRESS_ISSUE",
            "language": "hinglish",
            "status": "active",
            "customer_message": "House 12 MG Road, Apollo Hospital ke paas, 560001",
            "collected_data": {},
            "confirmation_received": False,
            "opted_out": False,
            "human_takeover": False,
            "reminder_count": 0,
            "city": "Bengaluru",
            "replies": [],
        }
    )
    assert state["pending_action"] == "update_address"
    assert "apollo hospital" in state["pending_payload"]["landmark"].lower()
    assert state["pending_payload"]["pincode"] == "560001"


@pytest.mark.asyncio
async def test_compiled_langgraph_routes_stop_immediately():
    state = await run_conversation_turn(
        {
            "conversation_id": "g-stop",
            "shipment_id": "s-stop",
            "awb": "AWB-STOP",
            "ndr_reason": "CUSTOMER_NOT_REACHABLE",
            "language": "en",
            "status": "active",
            "customer_message": "STOP",
            "collected_data": {},
            "confirmation_received": False,
            "opted_out": False,
            "human_takeover": False,
            "reminder_count": 0,
            "replies": [],
        }
    )
    assert state["opted_out"] is True
    assert state["pending_action"] == "opt_out"
    assert state["replies"]


def test_mock_tms_store_isolates_tenants():
    local_store = TMSStore()
    local_store.load_data()
    page = local_store.list_shipments(page=1, per_page=1, tenant_key="tenant-A")
    awb = page["items"][0]["awb"]

    local_store.execute_action(
        awb,
        "confirm_rto",
        {"reason": "Tenant A refused"},
        idempotency_key="idem-a-1",
        tenant_key="tenant-A",
    )
    assert local_store.get_shipment(awb, tenant_key="tenant-A")["status"] == "RTO_CONFIRMED"
    assert local_store.get_shipment(awb, tenant_key="tenant-B")["status"] == "NDR_PENDING"


def test_synthetic_only_mock_store_ignores_dataset_files(tmp_path, monkeypatch):
    from mock_tms import store as mock_store

    dataset_path = tmp_path / "ndr_events.jsonl"
    dataset_path.write_text('{"awb":"DLV-PRIVATE-001"}\n', encoding="utf-8")
    monkeypatch.setattr(mock_store, "DATASET_PATH", dataset_path)
    monkeypatch.setattr(
        mock_store, "SYNTHETIC_DEMO_PATH", tmp_path / "synthetic_demo.jsonl"
    )

    local_store = TMSStore()
    assert local_store.enable_synthetic_only() == 40
    assert "DLV-PRIVATE-001" not in local_store._seed_shipments
    assert all(
        record["simulated"] for record in local_store._seed_shipments.values()
    )


def test_pincode_serviceability_rules():
    assert _is_serviceable_pincode("560001") is True
    assert _is_serviceable_pincode("110001") is True
    assert _is_serviceable_pincode("999999") is False
    assert _is_serviceable_pincode("560999") is False
    assert _is_serviceable_pincode("012345") is False
    assert _is_serviceable_pincode("ABC123") is False


@pytest.mark.asyncio
async def test_voice_adapter_respects_opt_out_and_reminder_guard():
    with pytest.raises(ValueError, match="opted-out"):
        await voice_adapter.place_escalation_call(
            language="en",
            ndr_reason="CUSTOMER_NOT_REACHABLE",
            opted_out=True,
            reminder_count=1,
        )
    with pytest.raises(ValueError, match="single-reminder"):
        await voice_adapter.place_escalation_call(
            language="en",
            ndr_reason="CUSTOMER_NOT_REACHABLE",
            opted_out=False,
            reminder_count=0,
        )
    res = await voice_adapter.place_escalation_call(
        language="ta",
        ndr_reason="CUSTOMER_NOT_REACHABLE",
        opted_out=False,
        reminder_count=1,
    )
    assert res.simulated is True
    assert res.status == "completed_simulated"


def test_session_cookie_auth_flow(monkeypatch):
    monkeypatch.setattr(settings, "session_secret", "s" * 40)
    monkeypatch.setattr(
        settings, "evaluation_credential_encryption_key", Fernet.generate_key().decode()
    )
    monkeypatch.setattr(settings, "tenant_fingerprint_key", "f" * 40)
    fp = tenant_fingerprint("tenant-ops-demo-key")
    strong_ops_key = "k" * 40
    monkeypatch.setattr(settings, "operations_tenant_keys", {fp: strong_ops_key})

    token = create_session_token(fp)
    assert verify_session_token(token) == fp
    assert verify_session_token(token + "tamper") is None

    async def no_op():
        return None

    async def wait():
        await asyncio.Event().wait()

    async def allow_login(_session, _key):
        return True, 0

    async def ignore_attempt(_session, _key):
        return None

    monkeypatch.setattr("app.main.recover_stale_work", no_op)
    monkeypatch.setattr("app.main.reminder_scheduler", wait)
    monkeypatch.setattr("app.main.login_rate_limiter.check", allow_login)
    monkeypatch.setattr("app.main.login_rate_limiter.record_failure", ignore_attempt)
    monkeypatch.setattr("app.main.login_rate_limiter.clear", ignore_attempt)
    with TestClient(app) as client:
        bad = client.post("/api/auth/login", json={"api_key": "wrong-key"})
        assert bad.status_code == 401
        ok = client.post("/api/auth/login", json={"api_key": strong_ops_key})
        assert ok.status_code == 200
        assert ok.json()["authenticated"] is True
        me = client.get("/api/auth/me")
        assert me.status_code == 200
        assert me.json()["tenant_id_prefix"] == fp[:12]
        out = client.post("/api/auth/logout")
        assert out.status_code == 200
        assert client.get("/api/auth/me").status_code == 401
