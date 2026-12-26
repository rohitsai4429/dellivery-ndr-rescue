import json
import uuid

import httpx
import pytest
import respx

from app.integrations.tms_client import TMSClient, TMSContractError


def test_empty_explicit_api_key_does_not_fall_back_to_global_key(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "tms_api_key", "global-credential")

    with pytest.raises(ValueError, match="non-empty TMS API key"):
        TMSClient(api_key="")


@pytest.mark.asyncio
async def test_render_internal_mock_hostport_gets_http_scheme(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "tms_use_mock", True)
    monkeypatch.setattr(settings, "tms_mock_url", "dellivery-ndr-rescue-mock:10000")
    client = TMSClient(api_key="hostport-test")
    try:
        assert client.base_url == "http://dellivery-ndr-rescue-mock:10000"
    finally:
        await client.close()


@pytest.mark.asyncio
@respx.mock
async def test_retry_after_server_failure():
    client = TMSClient(api_key="retry-test")

    route = respx.get(f"{client.base_url}/v1/shipments/TEST001").mock(
        side_effect=[
            httpx.Response(500),
            httpx.Response(200, json={"awb": "TEST001", "status": "open"}),
        ]
    )

    try:
        result = await client.get_shipment("TEST001")

        assert result["awb"] == "TEST001"
        assert route.call_count == 2

    finally:
        await client.close()


@pytest.mark.asyncio
@respx.mock
async def test_lost_write_response():
    client = TMSClient(api_key="lost-response-test")
    key = str(uuid.uuid4())

    route = respx.post(f"{client.base_url}/v1/shipments/TEST002/reattempt").mock(
        side_effect=[
            httpx.ReadTimeout("Response lost"),
            httpx.Response(
                200,
                json={
                    "success": True,
                    "status": "REATTEMPT_SCHEDULED",
                },
            ),
        ]
    )

    try:
        result = await client.execute_action(
            awb="TEST002",
            action="reschedule",
            payload={
                "delivery_date": "2026-12-23",
                "slot": "morning",
            },
            idempotency_key=key,
        )

        assert result["success"] is True
        assert route.call_count == 2

        for call in route.calls:
            assert call.request.headers["Idempotency-Key"] == key
            assert call.request.headers["Authorization"] == "Bearer lost-response-test"
            assert call.request.read() == (
                b'{"date":"2026-12-23","slot":"morning",'
                b'"note":"Customer-confirmed reattempt"}'
            )

    finally:
        await client.close()


@pytest.mark.asyncio
@respx.mock
async def test_no_retry_on_invalid_request():
    client = TMSClient(api_key="validation-test")

    route = respx.get(f"{client.base_url}/v1/shipments/INVALID").mock(
        return_value=httpx.Response(404)
    )

    try:
        with pytest.raises(httpx.HTTPStatusError):
            await client.get_shipment("INVALID")

        assert route.call_count == 1

    finally:
        await client.close()


@pytest.mark.asyncio
async def test_write_requires_idempotency_key():
    client = TMSClient(api_key="missing-key-test")

    try:
        with pytest.raises(ValueError):
            await client.request(
                "POST",
                "/v1/shipments/TEST003/reattempt",
                json={},
            )

    finally:
        await client.close()


@pytest.mark.asyncio
@respx.mock
async def test_ndr_pagination_uses_official_parameters_and_next_page(monkeypatch):
    from app.integrations import tms_client

    async def no_wait(_delay):
        return None

    monkeypatch.setattr(tms_client.asyncio, "sleep", no_wait)
    client = TMSClient(api_key="pagination-test")
    route = respx.get(f"{client.base_url}/v1/ndr").mock(
        side_effect=[
            httpx.Response(
                200,
                json={
                    "items": [{"awb": "TEST100"}],
                    "next_page": 2,
                },
            ),
            httpx.Response(
                200,
                json={
                    "items": [{"awb": "TEST101"}],
                    "next_page": None,
                },
            ),
        ]
    )

    try:
        results = [
            item
            async for item in client.iter_ndr(
                status="closed",
                per_page=20,
                awb="TEST100",
            )
        ]
        assert [item["awb"] for item in results] == ["TEST100", "TEST101"]
        assert route.call_count == 2
        assert [dict(call.request.url.params) for call in route.calls] == [
            {"status": "closed", "page": "1", "per_page": "20", "awb": "TEST100"},
            {"status": "closed", "page": "2", "per_page": "20", "awb": "TEST100"},
        ]
    finally:
        await client.close()


@pytest.mark.asyncio
@respx.mock
async def test_retry_after_is_respected_for_rate_limit(monkeypatch):
    from app.integrations import tms_client

    delays = []

    async def capture_wait(delay):
        delays.append(delay)

    monkeypatch.setattr(tms_client.asyncio, "sleep", capture_wait)
    client = TMSClient(api_key="rate-limit-test")
    route = respx.get(f"{client.base_url}/v1/shipments/TEST004").mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "7"}),
            httpx.Response(200, json={"awb": "TEST004", "status": "open"}),
        ]
    )
    try:
        result = await client.get_shipment("TEST004")
        assert result["awb"] == "TEST004"
        assert route.call_count == 2
        assert delays and delays[0] >= 7
    finally:
        await client.close()


@pytest.mark.asyncio
@respx.mock
async def test_pincode_response_requires_documented_boolean():
    client = TMSClient(api_key="pincode-test")
    respx.get(f"{client.base_url}/v1/pincodes/560001").mock(
        return_value=httpx.Response(200, json={"available": True})
    )
    try:
        with pytest.raises(TMSContractError, match="serviceable field"):
            await client.check_pincode("560001")
    finally:
        await client.close()


@pytest.mark.asyncio
@respx.mock
async def test_timeline_is_read_from_shipment_response():
    client = TMSClient(api_key="timeline-test")
    respx.get(f"{client.base_url}/v1/shipments/TEST005").mock(
        return_value=httpx.Response(
            200,
            json={"awb": "TEST005", "status": "open", "timeline": [{"event": "NDR"}]},
        )
    )
    try:
        assert await client.get_timeline("TEST005") == [{"event": "NDR"}]
    finally:
        await client.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("action", "payload", "path", "provider_payload"),
    [
        (
            "reschedule",
            {"delivery_date": "2026-12-24", "slot": "afternoon"},
            "/reattempt",
            {
                "date": "2026-12-24",
                "slot": "afternoon",
                "note": "Customer-confirmed reattempt",
            },
        ),
        (
            "update_address",
            {
                "line1": "42 New Road",
                "landmark": "Near Park",
                "city": "Delhi",
                "pincode": "110001",
            },
            "/address",
            {
                "line1": "42 New Road",
                "landmark": "Near Park",
                "city": "Delhi",
                "pincode": "110001",
            },
        ),
        (
            "switch_prepaid",
            {"confirmed": True},
            "/payment-mode",
            {"mode": "prepaid"},
        ),
        (
            "confirm_rto",
            {"reason": "Customer refused delivery"},
            "/rto",
            {"reason": "Customer refused delivery"},
        ),
        ("opt_out", {"reason": "STOP"}, "/opt-out", {}),
    ],
)
@respx.mock
async def test_action_payloads_match_official_contract(
    action,
    payload,
    path,
    provider_payload,
):
    client = TMSClient(api_key="action-contract-test")
    route = respx.post(f"{client.base_url}/v1/shipments/TEST006{path}").mock(
        return_value=httpx.Response(204)
    )
    try:
        result = await client.execute_action(
            awb="TEST006",
            action=action,
            payload=payload,
            idempotency_key=f"{action}-key",
        )
        assert result == {"success": True}
        assert route.call_count == 1
        request = route.calls[0].request
        assert request.headers["Authorization"] == "Bearer action-contract-test"
        assert request.headers["Idempotency-Key"] == f"{action}-key"
        assert json.loads(request.content) == provider_payload
    finally:
        await client.close()


@pytest.mark.asyncio
@respx.mock
async def test_webhook_registration_sends_only_url_and_idempotency_key():
    client = TMSClient(api_key="webhook-contract-test")
    route = respx.post(f"{client.base_url}/v1/webhooks").mock(
        return_value=httpx.Response(204)
    )
    try:
        result = await client.register_webhook("https://example.test/tms-hook")
        assert result == {}
        assert route.call_count == 1
        request = route.calls[0].request
        assert json.loads(request.content) == {
            "url": "https://example.test/tms-hook"
        }
        assert request.headers["Authorization"] == "Bearer webhook-contract-test"
        assert request.headers["Idempotency-Key"]
    finally:
        await client.close()


@pytest.mark.asyncio
@respx.mock
async def test_sandbox_tenant_creation_does_not_send_bearer_auth():
    from app.core.config import settings

    route = respx.post(
        f"{settings.tms_mock_url.rstrip('/')}/v1/sandbox/tenants"
    ).mock(return_value=httpx.Response(201, json={"api_key": "mock-tenant-key"}))
    result = await TMSClient.create_sandbox_tenant("integration-test")
    assert result == {"api_key": "mock-tenant-key"}
    request = route.calls[0].request
    assert "Authorization" not in request.headers
    assert request.headers["Idempotency-Key"]
    assert json.loads(request.content) == {"name": "integration-test"}


@pytest.mark.asyncio
@respx.mock
async def test_sandbox_ndr_creation_uses_bearer_and_idempotency():
    client = TMSClient(api_key="sandbox-ndr-test")
    route = respx.post(f"{client.base_url}/v1/sandbox/ndr").mock(
        return_value=httpx.Response(
            201,
            json={"ndr_id": "NDR-1", "awb": "DLV-1"},
        )
    )
    try:
        result = await client.create_sandbox_ndr(
            reason_code="ADDRESS_ISSUE",
            language="en",
            customer_name="Synthetic Test",
            idempotency_key="ndr-test-key",
        )
        assert result == {"ndr_id": "NDR-1", "awb": "DLV-1"}
        request = route.calls[0].request
        assert request.headers["Authorization"] == "Bearer sandbox-ndr-test"
        assert request.headers["Idempotency-Key"] == "ndr-test-key"
        assert json.loads(request.content) == {
            "reason_code": "ADDRESS_ISSUE",
            "language": "en",
            "customer_name": "Synthetic Test",
        }
    finally:
        await client.close()


@pytest.mark.asyncio
@respx.mock
async def test_official_mode_never_falls_back_to_mock(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "tms_use_mock", False)
    monkeypatch.setattr(settings, "tms_base_url", "https://official.example.test")
    official = respx.get(
        "https://official.example.test/v1/shipments/TEST007"
    ).mock(return_value=httpx.Response(200, json={"status": "in_transit"}))
    client = TMSClient(api_key="official-test-key")
    try:
        shipment = await client.get_shipment("TEST007")
        assert shipment["status"] == "in_transit"
        assert official.call_count == 1
        assert client.base_url == "https://official.example.test"
    finally:
        await client.close()
