import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from mock_tms.main import app


def test_mock_tms_matches_supplied_sandbox_contract():
    with TestClient(app) as client:
        tenant_response = client.post(
            "/v1/sandbox/tenants",
            json={"name": "contract-test"},
            headers={"Idempotency-Key": "tenant-create-key"},
        )
        assert tenant_response.status_code == 200
        tenant = tenant_response.json()
        assert tenant["simulated"] is True
        auth = {"Authorization": f"Bearer {tenant['api_key']}"}

        assert (
            client.post(
                "/v1/sandbox/tenants",
                json={"name": "contract-test"},
                headers={"Idempotency-Key": "tenant-create-key"},
            ).json()["api_key"]
            == tenant["api_key"]
        )

        open_ndr = client.get(
            "/v1/ndr",
            params={"status": "open", "page": 1, "per_page": 2},
            headers=auth,
        )
        assert open_ndr.status_code == 200
        assert len(open_ndr.json()["items"]) == 2
        assert open_ndr.json()["next_page"] is not None
        awb = open_ndr.json()["items"][0]["awb"]
        assert client.get(
            "/v1/ndr",
            params={"status": "open", "page": 1, "per_page": 50, "awb": awb},
            headers=auth,
        ).json()["items"][0]["awb"] == awb

        created = client.post(
            "/v1/sandbox/ndr",
            json={
                "reason_code": "ADDRESS_ISSUE",
                "language": "en",
                "customer_name": "Contract Test",
            },
            headers={**auth, "Idempotency-Key": "ndr-create-key"},
        )
        assert created.status_code == 200
        synthetic = created.json()
        assert synthetic["simulated"] is True
        assert client.post(
            "/v1/sandbox/ndr",
            json={
                "reason_code": "ADDRESS_ISSUE",
                "language": "en",
                "customer_name": "Contract Test",
            },
            headers={**auth, "Idempotency-Key": "ndr-create-key"},
        ).json() == synthetic

        awb = synthetic["awb"]
        shipment = client.get(f"/v1/shipments/{awb}", headers=auth)
        assert shipment.status_code == 200
        assert isinstance(shipment.json()["timeline"], list)
        assert client.get("/v1/pincodes/560001", headers=auth).json()[
            "serviceable"
        ] is True
        assert client.get("/v1/pincodes/000000", headers=auth).json()[
            "serviceable"
        ] is False

        date = datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1)
        if date.weekday() == 6:
            date += timedelta(days=1)
        headers = {**auth, "Idempotency-Key": "reattempt-key"}
        reattempt = client.post(
            f"/v1/shipments/{awb}/reattempt",
            json={"date": date.isoformat(), "slot": "morning", "note": "confirmed"},
            headers=headers,
        )
        assert reattempt.status_code == 200
        assert client.post(
            f"/v1/shipments/{awb}/reattempt",
            json={"date": date.isoformat(), "slot": "morning", "note": "confirmed"},
            headers=headers,
        ).json() == reattempt.json()

        actions = [
            (
                "/address",
                {"line1": "42 New Road", "landmark": "Near Park", "city": "Delhi", "pincode": "560001"},
                "address-key",
            ),
            ("/payment-mode", {"mode": "prepaid"}, "payment-key"),
            ("/rto", {"reason": "Customer refused delivery"}, "rto-key"),
            ("/opt-out", {}, "optout-key"),
        ]
        for path, body, key in actions:
            response = client.post(
                f"/v1/shipments/{awb}{path}",
                json=body,
                headers={**auth, "Idempotency-Key": key},
            )
            assert response.status_code == 200

        shipment = client.get(f"/v1/shipments/{awb}", headers=auth).json()
        assert len(shipment["timeline"]) == 5
        closed = client.get(
            "/v1/ndr",
            params={"status": "closed", "page": 1, "per_page": 50, "awb": awb},
            headers=auth,
        )
        assert [item["awb"] for item in closed.json()["items"]] == [awb]

        registered = client.post(
            "/v1/webhooks",
            json={"url": "https://callback.example.test/ndr"},
            headers={**auth, "Idempotency-Key": "webhook-key"},
        )
        assert registered.status_code == 200
        assert registered.json()["registered"] is True


def test_mock_tms_requires_bearer_auth_and_idempotency_for_writes():
    with TestClient(app) as client:
        assert client.get("/v1/ndr").status_code == 401
        response = client.post(
            "/v1/sandbox/tenants",
            json={"name": "missing-idempotency"},
        )
        assert response.status_code == 400
