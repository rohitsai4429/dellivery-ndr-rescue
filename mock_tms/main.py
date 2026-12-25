import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Header, HTTPException, Query

from mock_tms.middleware import TMSMiddleware
from mock_tms.schemas import (
    AddressUpdateRequest,
    OptOutRequest,
    PrepaidRequest,
    ReattemptRequest,
    RTORequest,
    SandboxNDRRequest,
    SandboxTenantRequest,
    WebhookRequest,
)
from mock_tms.store import store

SERVICEABLE_PREFIXES = (
    "11",
    "12",
    "20",
    "22",
    "30",
    "38",
    "40",
    "41",
    "44",
    "50",
    "56",
    "60",
    "64",
    "70",
    "80",
)


def _is_serviceable_pincode(pincode: str) -> bool:
    if not re.fullmatch(r"[1-9][0-9]{5}", pincode):
        return False
    if pincode.endswith("999"):
        return False
    return pincode.startswith(SERVICEABLE_PREFIXES)


def _bearer_key(authorization: str) -> str:
    scheme, separator, key = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not key.strip():
        raise HTTPException(401, "Authorization: Bearer <key> is required")
    return key.strip()


@asynccontextmanager
async def lifespan(app: FastAPI):
    count = store.load_data()
    print(f"Mock TMS loaded {count} shipments")
    yield


app = FastAPI(
    title="Dellivery Local Mock TMS",
    version="0.3.0",
    lifespan=lifespan,
)
app.add_middleware(TMSMiddleware)


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "provider": "mock",
        "seed_shipments": store.seed_count(),
        "isolated_tenants": store.tenant_count(),
        "simulated": True,
    }


@app.post("/v1/sandbox/tenants")
def create_sandbox_tenant(
    request: SandboxTenantRequest,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1),
):
    try:
        return store.create_sandbox_tenant(request.name, idempotency_key)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/v1/pincodes/{pincode}")
def check_pincode(
    pincode: str,
    authorization: str = Header(alias="Authorization"),
):
    _bearer_key(authorization)
    valid_format = bool(re.fullmatch(r"[1-9][0-9]{5}", pincode))
    serviceable = _is_serviceable_pincode(pincode)
    return {
        "pincode": pincode,
        "valid_format": valid_format,
        "serviceable": serviceable,
        "simulated": True,
        "reason": (
            None
            if serviceable
            else (
                "Invalid Indian pincode format"
                if not valid_format
                else "Pincode outside simulated service zone"
            )
        ),
    }


@app.get("/v1/ndr")
def list_ndr(
    status: str = Query("open", pattern="^(open|closed)$"),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=50),
    awb: str | None = Query(None, min_length=1),
    authorization: str = Header(alias="Authorization"),
):
    try:
        return store.list_shipments(
            page=page,
            per_page=per_page,
            status=status,
            awb=awb,
            tenant_key=_bearer_key(authorization),
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/v1/shipments/{awb}")
def get_shipment(
    awb: str,
    authorization: str = Header(alias="Authorization"),
):
    shipment = store.get_shipment(awb, tenant_key=_bearer_key(authorization))
    if shipment is None:
        raise HTTPException(404, "Shipment not found")
    return shipment


def perform_action(awb, action, payload, key, tenant_key):
    try:
        return store.execute_action(
            awb, action, payload, key, tenant_key=tenant_key
        )
    except KeyError as exc:
        raise HTTPException(404, "Shipment not found") from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/v1/sandbox/ndr")
def create_sandbox_ndr(
    request: SandboxNDRRequest,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1),
    authorization: str = Header(alias="Authorization"),
):
    try:
        return store.create_sandbox_ndr(
            request.reason_code,
            request.language,
            request.customer_name,
            _bearer_key(authorization),
            idempotency_key,
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/v1/shipments/{awb}/reattempt")
def reattempt(
    awb: str,
    request: ReattemptRequest,
    key: str = Header(alias="Idempotency-Key", min_length=1),
    authorization: str = Header(alias="Authorization"),
):
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    if not today <= request.date <= today + timedelta(days=3):
        raise HTTPException(422, "Invalid reattempt date")
    if request.date.weekday() == 6:
        raise HTTPException(422, "Sunday reattempt unavailable")
    return perform_action(
        awb,
        "reschedule",
        {
            "delivery_date": request.date.isoformat(),
            "slot": request.slot,
            "note": request.note,
        },
        key,
        _bearer_key(authorization),
    )


@app.post("/v1/shipments/{awb}/address")
def update_address(
    awb: str,
    request: AddressUpdateRequest,
    key: str = Header(alias="Idempotency-Key", min_length=1),
    authorization: str = Header(alias="Authorization"),
):
    if not _is_serviceable_pincode(request.pincode):
        raise HTTPException(422, "Pincode is not serviceable")
    return perform_action(
        awb,
        "update_address",
        request.model_dump(),
        key,
        _bearer_key(authorization),
    )


@app.post("/v1/shipments/{awb}/payment-mode")
def switch_prepaid(
    awb: str,
    request: PrepaidRequest,
    key: str = Header(alias="Idempotency-Key", min_length=1),
    authorization: str = Header(alias="Authorization"),
):
    return perform_action(
        awb,
        "switch_prepaid",
        {"confirmed": True, "mode": request.mode},
        key,
        _bearer_key(authorization),
    )


@app.post("/v1/shipments/{awb}/rto")
def confirm_rto(
    awb: str,
    request: RTORequest,
    key: str = Header(alias="Idempotency-Key", min_length=1),
    authorization: str = Header(alias="Authorization"),
):
    return perform_action(
        awb,
        "confirm_rto",
        request.model_dump(),
        key,
        _bearer_key(authorization),
    )


@app.post("/v1/shipments/{awb}/opt-out")
def opt_out(
    awb: str,
    request: OptOutRequest,
    key: str = Header(alias="Idempotency-Key", min_length=1),
    authorization: str = Header(alias="Authorization"),
):
    return perform_action(
        awb,
        "opt_out",
        request.model_dump(),
        key,
        _bearer_key(authorization),
    )


@app.post("/v1/webhooks")
def register_webhook(
    request: WebhookRequest,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1),
    authorization: str = Header(alias="Authorization"),
):
    parsed = urlparse(request.url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(422, "Webhook URL must be an absolute HTTP(S) URL")
    try:
        return store.register_webhook(
            request.url,
            tenant_key=_bearer_key(authorization),
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
