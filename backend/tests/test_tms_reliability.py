import uuid

import httpx
import pytest
import respx

from app.integrations.tms_client import TMSClient


@pytest.mark.asyncio
@respx.mock
async def test_retry_after_server_failure():
    client = TMSClient(api_key="retry-test")

    route = respx.get(
        f"{client.base_url}/v1/shipments/TEST001"
    ).mock(
        side_effect=[
            httpx.Response(500),
            httpx.Response(200, json={"awb": "TEST001"}),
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

    route = respx.post(
        f"{client.base_url}/v1/shipments/TEST002/reschedule"
    ).mock(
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

    finally:
        await client.close()


@pytest.mark.asyncio
@respx.mock
async def test_no_retry_on_invalid_request():
    client = TMSClient(api_key="validation-test")

    route = respx.get(
        f"{client.base_url}/v1/shipments/INVALID"
    ).mock(return_value=httpx.Response(404))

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
                "/v1/shipments/TEST003/reschedule",
                json={},
            )

    finally:
        await client.close()