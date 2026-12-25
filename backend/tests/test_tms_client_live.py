import pytest

from app.integrations.tms_client import TMSClient

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_tms_pagination():
    client = TMSClient(api_key="integration-test")

    try:
        result = await client.list_ndr(page=1)

        assert len(result["items"]) == 50
        assert result["total"] == 2000
        assert result["next_page"] == 2

        awb = result["items"][0]["awb"]

        shipment = await client.get_shipment(awb)

        assert shipment["awb"] == awb
        assert isinstance(await client.get_timeline(awb), list)

    finally:
        await client.close()
