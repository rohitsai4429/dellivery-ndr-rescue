from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from mock_tms.middleware import TMSMiddleware

from fastapi import FastAPI, HTTPException, Header, Query

from mock_tms.store import store
from mock_tms.schemas import (
    RescheduleRequest,
    AddressUpdateRequest,
    RTORequest,
    PrepaidRequest,
    OptOutRequest,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    count = store.load_data()
    print(f"Mock TMS loaded {count} shipments")
    yield


app = FastAPI(
    title="Dellivery Local Mock TMS",
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(TMSMiddleware)


@app.get("/health")
def health():
    return {"status": "healthy", "provider": "mock"}


@app.get("/v1/ndr")
def list_ndr(
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=50),
):
    return store.list_shipments(page, limit)


@app.get("/v1/shipments/{awb}")
def get_shipment(awb: str):
    shipment = store.get_shipment(awb)

    if shipment is None:
        raise HTTPException(404, "Shipment not found")

    return shipment


def perform_action(awb, action, payload, key):
    try:
        return store.execute_action(awb, action, payload, key)
    except KeyError:
        raise HTTPException(404, "Shipment not found")
    except ValueError as exc:
        raise HTTPException(409, str(exc))


@app.post("/v1/shipments/{awb}/reschedule")
def reschedule(
    awb: str,
    request: RescheduleRequest,
    key: str = Header(alias="Idempotency-Key", min_length=1),
):
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    requested = request.delivery_date

    if not today <= requested <= today + timedelta(days=3):
        raise HTTPException(422, "Invalid delivery date")

    if requested.weekday() == 6:
        raise HTTPException(422, "Sunday delivery unavailable")

    return perform_action(
        awb,
        "reschedule",
        request.model_dump(mode="json"),
        key,
    )


@app.post("/v1/shipments/{awb}/address")
def update_address(
    awb: str,
    request: AddressUpdateRequest,
    key: str = Header(alias="Idempotency-Key", min_length=1),
):
    return perform_action(
        awb, "update_address", request.model_dump(), key
    )


@app.post("/v1/shipments/{awb}/rto")
def confirm_rto(
    awb: str,
    request: RTORequest,
    key: str = Header(alias="Idempotency-Key", min_length=1),
):
    return perform_action(
        awb, "confirm_rto", request.model_dump(), key
    )


@app.post("/v1/shipments/{awb}/prepaid")
def switch_prepaid(
    awb: str,
    request: PrepaidRequest,
    key: str = Header(alias="Idempotency-Key", min_length=1),
):
    return perform_action(
        awb, "switch_prepaid", request.model_dump(), key
    )


@app.post("/v1/shipments/{awb}/opt-out")
def opt_out(
    awb: str,
    request: OptOutRequest,
    key: str = Header(alias="Idempotency-Key", min_length=1),
):
    return perform_action(
        awb, "opt_out", request.model_dump(), key
    )


@app.get("/v1/shipments/{awb}/timeline")
def timeline(awb: str):
    try:
        return store.get_timeline(awb)
    except KeyError:
        raise HTTPException(404, "Shipment not found")