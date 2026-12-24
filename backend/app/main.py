# ruff: noqa: B008
import asyncio
import hashlib
import json
import logging
import secrets
import hmac
from collections import Counter
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import mean, median
from urllib.parse import urlparse

import httpx
from fastapi import (
    Cookie,
    Depends,
    FastAPI,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import asc, desc, func, select, text, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.config import ROOT_DIR, settings
from app.core.credentials import (
    CredentialConfigurationError,
    decrypt_credential,
    encrypt_credential,
    tenant_fingerprint,
)
from app.core.database import AsyncSessionLocal, engine, get_db
from app.core.session import (
    SESSION_COOKIE_NAME,
    CUSTOMER_SESSION_COOKIE_NAME,
    create_session_token,
    verify_session_token,
    verify_customer_session_token,
)
from app.integrations.tms_client import TMSClient, TMSContractError
from app.models.entities import (
    Brand,
    Conversation,
    Customer,
    Message,
    Reminder,
    Shipment,
    TimelineEvent,
    TMSAction,
    TMSWebhookEvent,
    TMSWebhookRegistration,
    VoiceCall,
)
from app.services.action_executor import (
    ActionConflict,
    ActionNotFound,
    action_executor,
)
from app.services.conversation_service import (
    conversation_service,
    llm_health,
    recover_stale_work,
    reminder_scheduler,
    scheduler_health,
)
from app.services.voice_adapter import voice_adapter

REPORTS_DIR = ROOT_DIR / "evaluation" / "reports"
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await recover_stale_work()
    scheduler_task = asyncio.create_task(reminder_scheduler())
    try:
        yield
    finally:
        scheduler_task.cancel()
        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="Dellivery NDR Rescue AI",
    version=settings.app_version,
    description="AI-powered multilingual delivery recovery platform",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "OPTIONS"],
    allow_headers=["Content-Type", "X-Operations-Key"],
)


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------


class LoginRequest(BaseModel):
    api_key: str = Field(min_length=1, max_length=512)


class CustomerLoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=8, max_length=200)


class EvalStartRequest(BaseModel):
    awb: str = Field(min_length=1, max_length=100)
    tms_api_key: str = Field(min_length=1, max_length=512)

    @field_validator("awb", "tms_api_key")
    @classmethod
    def reject_blank_fields(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Field must not be blank")
        return value


class EvalMessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)

    @field_validator("text")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message must not be blank")
        return value


class DemoStartRequest(BaseModel):
    awb: str = Field(min_length=1, max_length=100)


class HumanReplyRequest(EvalMessageRequest):
    pass


class BrandConfigRequest(BaseModel):
    tone: str = Field(min_length=1, max_length=50)
    supported_languages: list[str] = Field(min_length=1, max_length=4)
    allowed_actions: list[str] = Field(max_length=5)
    reminder_interval_minutes: int = Field(default=30, ge=5, le=1440)
    messaging_preferences: dict = Field(default_factory=dict)

    @field_validator("supported_languages")
    @classmethod
    def validate_languages(cls, values: list[str]) -> list[str]:
        supported = {"en", "hi", "hinglish", "ta"}
        if len(set(values)) != len(values) or not set(values) <= supported:
            raise ValueError("Unsupported or duplicate brand language")
        return values

    @field_validator("allowed_actions")
    @classmethod
    def validate_actions(cls, values: list[str]) -> list[str]:
        allowed = {
            "reschedule",
            "update_address",
            "confirm_rto",
            "switch_prepaid",
        }
        if len(set(values)) != len(values) or not set(values) <= allowed:
            raise ValueError("Unsupported or duplicate brand action")
        return values


# ---------------------------------------------------------------------------
# Auth & Feature Gates
# ---------------------------------------------------------------------------


def require_eval() -> None:
    if not settings.enable_eval_endpoints:
        raise HTTPException(status_code=404, detail="Not Found")


def require_demo() -> None:
    if not settings.enable_demo_mode:
        raise HTTPException(status_code=404, detail="Demo mode is disabled")


def _match_operations_key(raw_key: str) -> str | None:
    if not settings.operations_tenant_keys or not raw_key:
        return None
    matched = [
        tenant_id
        for tenant_id, configured_key in settings.operations_tenant_keys.items()
        if secrets.compare_digest(raw_key, configured_key)
    ]
    return matched[0] if len(matched) == 1 else None


def require_operations(
    x_operations_key: str = Header(default=""),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> str:
    if x_operations_key:
        tenant_id = _match_operations_key(x_operations_key)
        if tenant_id:
            return tenant_id
        raise HTTPException(status_code=401, detail="Unauthorized")
    tenant_id = verify_session_token(session_cookie)
    if tenant_id:
        return tenant_id
    raise HTTPException(status_code=401, detail="Unauthorized")


async def _tenant_tms_credential(db, tenant_id: str) -> str:
    conversation = await db.scalar(
        select(Conversation)
        .join(Shipment, Shipment.id == Conversation.shipment_id)
        .where(
            Shipment.tenant_id == tenant_id,
            Conversation.encrypted_tms_credential.is_not(None),
        )
        .order_by(desc(Conversation.created_at))
        .limit(1)
    )
    if conversation is None or not conversation.encrypted_tms_credential:
        raise HTTPException(
            status_code=503,
            detail="No encrypted TMS credential is available for this tenant",
        )
    try:
        credential = decrypt_credential(conversation.encrypted_tms_credential)
        matches_tenant = tenant_fingerprint(credential) == tenant_id
    except CredentialConfigurationError as exc:
        raise HTTPException(
            status_code=503,
            detail="The tenant TMS credential could not be decrypted",
        ) from exc
    if not matches_tenant:
        raise HTTPException(
            status_code=409,
            detail="Stored TMS credential does not belong to this tenant",
        )
    return credential


async def _persist_webhook_event(db, registration, payload: dict) -> bool:
    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )
    event_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    existing = await db.scalar(
        select(TMSWebhookEvent).where(
            TMSWebhookEvent.webhook_id == registration.id,
            TMSWebhookEvent.event_hash == event_hash,
        )
    )
    if existing is not None:
        return True

    db.add(
        TMSWebhookEvent(
            webhook_id=registration.id,
            tenant_id=registration.tenant_id,
            event_hash=event_hash,
            payload=payload,
            processing_status="awaiting_contract_validation",
        )
    )
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing = await db.scalar(
            select(TMSWebhookEvent).where(
                TMSWebhookEvent.webhook_id == registration.id,
                TMSWebhookEvent.event_hash == event_hash,
            )
        )
        if existing is not None:
            return True
        raise
    return False


def _get_demo_tms_key() -> str:
    key = settings.demo_tms_api_key or settings.tms_api_key
    if not key or not key.strip():
        raise HTTPException(
            status_code=503,
            detail="Demo TMS credential is not configured",
        )
    return key.strip()


def _safe_pending_payload(payload: dict | None) -> dict:
    """Return non-PII summary of pending payload for operator console."""
    if not payload:
        return {}
    safe: dict = {}
    for k, v in payload.items():
        if k in {"delivery_date", "slot", "confirmed", "reason", "city"}:
            safe[k] = v
        elif k == "pincode" and isinstance(v, str) and len(v) == 6:
            safe[k] = f"{v[:2]}****"
        elif k in {"line1", "landmark"} and isinstance(v, str):
            safe[k] = f"[MASKED {len(v)} chars]"
    return safe


def _estimate_costs(
    total_conversations: int,
    total_actions: int,
    rescued_candidates: int,
    voice_calls_count: int,
) -> dict:
    # Conservative estimate using configured INR assumptions
    est_messages = total_conversations * 4
    est_comm_cost = round(est_messages * settings.cost_whatsapp_message_inr, 2)
    est_voice_cost = round(voice_calls_count * settings.cost_voice_call_inr, 2)
    # Deterministic fallback currently incurs zero LLM token cost unless live LLM ran
    est_llm_cost = 0.0
    total_cost = round(est_comm_cost + est_voice_cost + est_llm_cost, 2)
    return {
        "estimated_llm_cost_inr": est_llm_cost,
        "estimated_communication_cost_inr": est_comm_cost,
        "estimated_voice_cost_inr": est_voice_cost,
        "estimated_total_cost_inr": total_cost,
        "estimated_cost_per_conversation_inr": (
            round(total_cost / total_conversations, 2) if total_conversations else None
        ),
        "estimated_cost_per_action_inr": (
            round(total_cost / total_actions, 2) if total_actions else None
        ),
        "estimated_avoided_rto_cost_low_inr": round(
            rescued_candidates * settings.cost_rto_low_inr, 2
        ),
        "estimated_avoided_rto_cost_high_inr": round(
            rescued_candidates * settings.cost_rto_high_inr, 2
        ),
        "assumptions": {
            "rto_cost_range_inr": [settings.cost_rto_low_inr, settings.cost_rto_high_inr],
            "whatsapp_message_inr": settings.cost_whatsapp_message_inr,
            "voice_call_inr": settings.cost_voice_call_inr,
            "note": (
                "Projected avoided RTO cost is based on initiated/completed rescue actions "
                "using the client's INR 150-200 RTO range, NOT realized delivery revenue."
            ),
        },
    }


# ---------------------------------------------------------------------------
# Health & Readiness
# ---------------------------------------------------------------------------


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "dellivery-ndr-rescue",
        "version": settings.app_version,
    }


@app.get("/ready")
async def readiness_check():
    db_ok = False
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            db_ok = True
    except (SQLAlchemyError, OSError):
        db_ok = False
    if not db_ok:
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {
        "status": "ready",
        "database": "connected",
        "tms_mode": "mock" if settings.tms_use_mock else "official",
    }


# ---------------------------------------------------------------------------
# Operator Session Auth (HttpOnly Cookie — no secrets embedded in frontend JS)
# ---------------------------------------------------------------------------


@app.post("/api/auth/login")
async def auth_login(request: LoginRequest, response: Response):
    tenant_id = _match_operations_key(request.api_key.strip())
    if not tenant_id:
        raise HTTPException(status_code=401, detail="Invalid operations key")
    try:
        token = create_session_token(tenant_id)
    except CredentialConfigurationError as exc:
        raise HTTPException(
            status_code=503, detail="Session authentication is not configured"
        ) from exc
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )
    return {
        "authenticated": True,
        "tenant_id_prefix": tenant_id[:12],
    }


@app.post("/api/auth/logout")
async def auth_logout(response: Response):
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"authenticated": False}


@app.post("/api/customer/auth/login")
async def customer_auth_login(
    request: CustomerLoginRequest,
    response: Response,
    db=Depends(get_db),
):
    email = request.email.strip().lower()
    customer = await db.scalar(select(Customer).where(Customer.email == email))
    if customer is None:
        raise HTTPException(status_code=401, detail="Invalid customer credentials")
    submitted_hash = hashlib.sha256(request.password.encode("utf-8")).hexdigest()
    if not secrets.compare_digest(submitted_hash, customer.password_hash):
        raise HTTPException(status_code=401, detail="Invalid customer credentials")
    token = create_session_token(
        customer.tenant_id,
        role="customer",
        customer_id=customer.id,
    )
    response.set_cookie(
        key=CUSTOMER_SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )
    return {"authenticated": True, "customer_id": customer.id, "name": customer.name}


@app.post("/api/customer/auth/logout")
async def customer_auth_logout(response: Response):
    response.delete_cookie(key=CUSTOMER_SESSION_COOKIE_NAME, path="/")
    return {"authenticated": False}


def require_customer(
    customer_session_cookie: str | None = Cookie(
        default=None,
        alias=CUSTOMER_SESSION_COOKIE_NAME,
    ),
) -> str:
    customer_id = verify_customer_session_token(customer_session_cookie)
    if not customer_id:
        raise HTTPException(status_code=401, detail="Customer authentication required")
    return customer_id


@app.get("/api/auth/me")
async def auth_me(
    x_operations_key: str = Header(default=""),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    tenant_id = (
        _match_operations_key(x_operations_key)
        if x_operations_key
        else verify_session_token(session_cookie)
    )
    if not tenant_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return {
        "authenticated": True,
        "tenant_id_prefix": tenant_id[:12],
        "tms_mode": "mock" if settings.tms_use_mock else "official",
    }


@app.get("/api/customer/me")
async def customer_me(
    customer_id: str = Depends(require_customer),
    db=Depends(get_db),
):
    customer = await db.get(Customer, customer_id)
    if not customer:
        raise HTTPException(status_code=401, detail="Customer account not found")
    return {
        "authenticated": True,
        "customer_id": customer.id,
        "name": customer.name,
        "email": customer.email,
        "tms_mode": "mock" if settings.tms_use_mock else "official",
    }


@app.get("/api/customer/shipments")
async def customer_shipments(
    customer_id: str = Depends(require_customer),
    db=Depends(get_db),
):
    customer = await db.get(Customer, customer_id)
    if not customer:
        raise HTTPException(status_code=401, detail="Customer account not found")
    shipments = (
        await db.execute(
            select(Shipment)
            .where(
                Shipment.tenant_id == customer.tenant_id,
                Shipment.customer_id == customer.id,
            )
            .order_by(desc(Shipment.created_at))
        )
    ).scalars().all()
    items = []
    for shipment in shipments:
        conversation = await db.scalar(
            select(Conversation)
            .where(Conversation.shipment_id == shipment.id)
            .order_by(desc(Conversation.created_at))
            .limit(1)
        )
        brand = await db.get(Brand, shipment.brand_id) if shipment.brand_id else None
        state = conversation.state or {} if conversation else {}
        items.append({
            "id": shipment.id,
            "awb": shipment.awb,
            "brand_name": brand.name if brand else "Dellivery",
            "status": shipment.status,
            "ndr_reason": shipment.ndr_reason,
            "preferred_language": shipment.preferred_language,
            "opted_out": shipment.opted_out,
            "scheduled_delivery": state.get("scheduled_delivery"),
            "delivery_slot": state.get("delivery_slot"),
            "conversation_id": conversation.id if conversation else None,
            "handler": "Human" if conversation and conversation.human_takeover else "AI",
            "conversation_status": conversation.status if conversation else "unstarted",
        })
    return {"items": items}


@app.get("/api/customer/conversations/{conversation_id}")
async def customer_conversation_detail(
    conversation_id: str,
    customer_id: str = Depends(require_customer),
    db=Depends(get_db),
):
    customer = await db.get(Customer, customer_id)
    conversation = await db.scalar(
        select(Conversation)
        .join(Shipment, Shipment.id == Conversation.shipment_id)
        .where(
            Conversation.id == conversation_id,
            Shipment.customer_id == customer_id,
            Shipment.tenant_id == customer.tenant_id if customer else "",
        )
    )
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    shipment = await db.get(Shipment, conversation.shipment_id)
    messages = (
        await db.execute(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at)
        )
    ).scalars().all()
    return {
        "conversation_id": conversation.id,
        "awb": shipment.awb,
        "status": conversation.status,
        "human_takeover": conversation.human_takeover,
        "language": conversation.language,
        "pending_action": (conversation.state or {}).get("pending_action"),
        "messages": [
            {
                "id": message.id,
                "sender": message.sender,
                "text": message.content,
                "created_at": message.created_at.isoformat(),
            }
            for message in messages
        ],
    }


@app.post("/api/customer/conversations/{conversation_id}/messages")
async def customer_send_message(
    conversation_id: str,
    request: EvalMessageRequest,
    customer_id: str = Depends(require_customer),
    db=Depends(get_db),
):
    customer = await db.get(Customer, customer_id)
    conversation = await db.scalar(
        select(Conversation)
        .join(Shipment, Shipment.id == Conversation.shipment_id)
        .where(
            Conversation.id == conversation_id,
            Shipment.customer_id == customer_id,
            Shipment.tenant_id == customer.tenant_id if customer else "",
        )
    )
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    replies = await conversation_service.handle_message(conversation.id, request.text)
    updated = await db.get(Conversation, conversation.id)
    shipment = await db.get(Shipment, updated.shipment_id)
    return {
        "messages": [{"text": text} for text in replies],
        "status": updated.status,
        "human_takeover": updated.human_takeover,
        "shipment_status": shipment.status if shipment else "unknown",
    }


# ---------------------------------------------------------------------------
# Mandatory Exact Evaluation Endpoints (Feature-Flagged)
# ---------------------------------------------------------------------------


@app.post("/api/eval/conversations")
async def eval_start(request: EvalStartRequest, _=Depends(require_eval)):
    try:
        conversation_id, messages = await conversation_service.initialize(
            request.awb,
            request.tms_api_key,
        )
    except CredentialConfigurationError as exc:
        raise HTTPException(
            status_code=503, detail="Evaluation credentials are unavailable"
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502, detail="TMS shipment lookup failed"
        ) from exc
    except TMSContractError as exc:
        raise HTTPException(
            status_code=502, detail="TMS shipment response did not match the contract"
        ) from exc
    return {
        "conversation_id": conversation_id,
        "messages": [{"text": text} for text in messages],
    }


@app.post("/api/eval/conversations/{conversation_id}/messages")
async def eval_message(
    conversation_id: str,
    request: EvalMessageRequest,
    _=Depends(require_eval),
):
    try:
        replies = await conversation_service.handle_message(
            conversation_id, request.text
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Conversation not found") from exc
    return {"messages": [{"text": text} for text in replies]}


# ---------------------------------------------------------------------------
# Tenant-scoped TMS Webhook Registration and Inbound Delivery
# ---------------------------------------------------------------------------


@app.post("/api/operations/webhooks/register")
async def register_tms_webhook(
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    base_url = settings.tms_webhook_public_base_url.rstrip("/")
    parsed_base = urlparse(base_url)
    if (
        parsed_base.scheme not in {"https", "http"}
        or not parsed_base.netloc
        or parsed_base.username
        or parsed_base.password
        or parsed_base.query
        or parsed_base.fragment
    ):
        raise HTTPException(
            status_code=503,
            detail="A valid public TMS webhook callback base URL is not configured",
        )
    if parsed_base.scheme != "https" and parsed_base.hostname not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:
        raise HTTPException(
            status_code=503,
            detail="Public TMS webhook callbacks must use HTTPS",
        )

    api_key = await _tenant_tms_credential(db, tenant_id)
    registration = await db.scalar(
        select(TMSWebhookRegistration)
        .where(TMSWebhookRegistration.tenant_id == tenant_id)
        .with_for_update()
    )
    if registration is None:
        token = secrets.token_urlsafe(32)
        registration = TMSWebhookRegistration(
            tenant_id=tenant_id,
            token_hash=hashlib.sha256(token.encode("ascii")).hexdigest(),
            encrypted_token=encrypt_credential(token),
            status="registering",
        )
        db.add(registration)
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            registration = await db.scalar(
                select(TMSWebhookRegistration)
                .where(TMSWebhookRegistration.tenant_id == tenant_id)
                .with_for_update()
            )
            if registration is None:
                raise
            token = decrypt_credential(registration.encrypted_token)
    else:
        try:
            token = decrypt_credential(registration.encrypted_token)
        except CredentialConfigurationError as exc:
            raise HTTPException(
                status_code=503,
                detail="The tenant webhook callback credential is unavailable",
            ) from exc
        if registration.status == "registered":
            return {
                "status": "registered",
                "provider": "mock" if settings.tms_use_mock else "official",
                "simulated": settings.tms_use_mock,
            }

    callback_url = f"{base_url}/api/webhooks/tms/{token}"
    client = TMSClient(api_key=api_key)
    try:
        await client.register_webhook(callback_url)
    except (httpx.HTTPError, TMSContractError, ValueError) as exc:
        registration.status = "uncertain"
        await db.commit()
        logger.warning("TMS webhook registration did not return success")
        raise HTTPException(
            status_code=502,
            detail="TMS webhook registration could not be confirmed",
        ) from exc
    finally:
        await client.close()

    registration.status = "registered"
    await db.commit()
    return {
        "status": "registered",
        "provider": "mock" if settings.tms_use_mock else "official",
        "simulated": settings.tms_use_mock,
    }


@app.post("/api/webhooks/tms/{token}", status_code=202)
async def receive_tms_webhook(
    token: str,
    request: Request,
    db=Depends(get_db),
):
    if len(token) < 32 or len(token) > 128:
        raise HTTPException(status_code=404, detail="Webhook not found")
    token_hash = hashlib.sha256(token.encode("ascii", errors="ignore")).hexdigest()
    registration = await db.scalar(
        select(TMSWebhookRegistration).where(
            TMSWebhookRegistration.token_hash == token_hash,
            TMSWebhookRegistration.status.in_(
                ("registering", "registered", "uncertain")
            ),
        )
    )
    if registration is None:
        raise HTTPException(status_code=404, detail="Webhook not found")

    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > 1_048_576:
        raise HTTPException(status_code=413, detail="Webhook payload is too large")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 1_048_576:
            raise HTTPException(status_code=413, detail="Webhook payload is too large")
    try:
        payload = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Webhook payload must be JSON") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Webhook event must be a JSON object")
    try:
        duplicate = await _persist_webhook_event(db, registration, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Webhook payload is not valid JSON") from exc
    return {"accepted": True, "duplicate": duplicate}


@app.get("/api/operations/webhooks/events")
async def list_tms_webhook_events(
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    events = (
        await db.execute(
            select(TMSWebhookEvent)
            .where(TMSWebhookEvent.tenant_id == tenant_id)
            .order_by(desc(TMSWebhookEvent.received_at))
            .limit(100)
        )
    ).scalars().all()
    return {
        "items": [
            {
                "id": event.id,
                "event_hash": event.event_hash[:12],
                "processing_status": event.processing_status,
                "received_at": event.received_at.isoformat(),
            }
            for event in events
        ],
        "total": len(events),
    }


# ---------------------------------------------------------------------------
# Isolated Public Demo Customer Chat Endpoints (Never expose TMS key to browser)
# ---------------------------------------------------------------------------


@app.get("/api/demo/shipments")
async def demo_list_shipments(
    limit: int = Query(default=20, ge=1, le=50),
    _=Depends(require_demo),
):
    demo_key = _get_demo_tms_key()
    client = TMSClient(api_key=demo_key)
    try:
        data = await client.list_ndr(page=1)
    except (httpx.HTTPError, TMSContractError) as exc:
        raise HTTPException(
            status_code=502, detail="Configured TMS provider is currently unavailable"
        ) from exc
    finally:
        await client.close()

    items = []
    for rec in data.get("items", [])[:limit]:
        customer = rec.get("customer") or {}
        address = rec.get("address") or {}
        items.append(
            {
                "awb": rec.get("awb"),
                "brand": rec.get("brand"),
                "reason_code": rec.get("reason_code"),
                "preferred_language": customer.get("preferred_language") or "en",
                "city": address.get("city"),
                "status": rec.get("status", "NDR_PENDING"),
                "payment_mode": rec.get("payment_mode", "COD"),
                "simulated": settings.tms_use_mock,
            }
        )
    return {"items": items, "tms_mode": "mock" if settings.tms_use_mock else "official"}


@app.post("/api/demo/conversations")
async def demo_start_conversation(
    request: DemoStartRequest,
    _=Depends(require_demo),
):
    demo_key = _get_demo_tms_key()
    try:
        conversation_id, messages = await conversation_service.initialize(
            request.awb.strip(),
            demo_key,
        )
    except CredentialConfigurationError as exc:
        raise HTTPException(
            status_code=503, detail="Demo encryption credentials are unavailable"
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502, detail="Unable to fetch shipment from TMS"
        ) from exc
    except TMSContractError as exc:
        raise HTTPException(
            status_code=502, detail="TMS shipment response did not match the contract"
        ) from exc
    return {
        "conversation_id": conversation_id,
        "messages": [{"text": t} for t in messages],
        "simulated": settings.tms_use_mock,
    }


@app.get("/api/demo/conversations/{conversation_id}")
async def demo_get_conversation(
    conversation_id: str,
    db=Depends(get_db),
    _=Depends(require_demo),
):
    demo_key = _get_demo_tms_key()
    demo_tenant = tenant_fingerprint(demo_key)
    conversation = await db.scalar(
        select(Conversation)
        .join(Shipment, Shipment.id == Conversation.shipment_id)
        .where(
            Conversation.id == conversation_id,
            Shipment.tenant_id == demo_tenant,
        )
    )
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    shipment = await db.get(Shipment, conversation.shipment_id)
    msgs = (
        (
            await db.execute(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.created_at)
            )
        )
        .scalars()
        .all()
    )
    state = conversation.state or {}
    return {
        "conversation_id": conversation.id,
        "awb": shipment.awb if shipment else None,
        "ndr_reason": shipment.ndr_reason if shipment else None,
        "language": conversation.language,
        "status": conversation.status,
        "human_takeover": conversation.human_takeover,
        "opted_out": bool(shipment and shipment.opted_out),
        "pending_action": state.get("pending_action"),
        "payment_link": state.get("payment_link"),
        "messages": [
            {
                "id": m.id,
                "sender": m.sender,
                "text": m.content,
                "created_at": m.created_at.isoformat(),
            }
            for m in msgs
        ],
    }


@app.post("/api/demo/conversations/{conversation_id}/messages")
async def demo_send_message(
    conversation_id: str,
    request: EvalMessageRequest,
    db=Depends(get_db),
    _=Depends(require_demo),
):
    demo_key = _get_demo_tms_key()
    demo_tenant = tenant_fingerprint(demo_key)
    conversation = await db.scalar(
        select(Conversation)
        .join(Shipment, Shipment.id == Conversation.shipment_id)
        .where(
            Conversation.id == conversation_id,
            Shipment.tenant_id == demo_tenant,
        )
    )
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    replies = await conversation_service.handle_message(conversation_id, request.text)
    # Re-fetch lightweight state
    async with AsyncSessionLocal() as rdb:
        updated = await rdb.get(Conversation, conversation_id)
        state = (updated.state or {}) if updated else {}
        return {
            "messages": [{"text": t} for t in replies],
            "status": updated.status if updated else "unknown",
            "language": updated.language if updated else "en",
            "human_takeover": bool(updated and updated.human_takeover),
            "pending_action": state.get("pending_action"),
            "payment_link": state.get("payment_link"),
        }


# ---------------------------------------------------------------------------
# Operations APIs (Strictly Tenant-Scoped)
# ---------------------------------------------------------------------------


@app.get("/api/operations/shipments")
async def list_shipments(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
    status: str | None = None,
    reason: str | None = None,
    language: str | None = None,
    brand: str | None = None,
    escalated: bool | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    search: str | None = None,
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    query = select(Shipment).where(Shipment.tenant_id == tenant_id)
    if status:
        query = query.where(Shipment.status == status)
    if reason:
        query = query.where(Shipment.ndr_reason == reason)
    if search:
        query = query.where(Shipment.awb.ilike(f"%{search.strip()}%"))
    if brand:
        query = query.join(Brand, Brand.id == Shipment.brand_id).where(
            Brand.name.ilike(f"%{brand.strip()}%")
        )
    if date_from:
        try:
            dt_from = datetime.fromisoformat(date_from)
            if dt_from.tzinfo is None:
                dt_from = dt_from.replace(tzinfo=UTC)
            query = query.where(Shipment.created_at >= dt_from)
        except ValueError as exc:
            raise HTTPException(400, "Invalid date_from parameter") from exc
    if date_to:
        try:
            dt_to = datetime.fromisoformat(date_to)
            if dt_to.tzinfo is None:
                dt_to = dt_to.replace(tzinfo=UTC)
            query = query.where(Shipment.created_at <= dt_to)
        except ValueError as exc:
            raise HTTPException(400, "Invalid date_to parameter") from exc
    if language or escalated is not None:
        query = query.join(Conversation, Conversation.shipment_id == Shipment.id)
        if language:
            query = query.where(Conversation.language == language)
        if escalated is True:
            query = query.where(Conversation.status == "escalated")
        elif escalated is False:
            query = query.where(Conversation.status != "escalated")
    query = query.distinct()
    total = (
        await db.execute(select(func.count()).select_from(query.subquery()))
    ).scalar_one()

    sort_col_map = {
        "awb": Shipment.awb,
        "status": Shipment.status,
        "ndr_reason": Shipment.ndr_reason,
        "created_at": Shipment.created_at,
    }
    sort_col = sort_col_map.get(sort_by, Shipment.created_at)
    order = asc(sort_col) if sort_dir.lower() == "asc" else desc(sort_col)
    shipments = (
        (
            await db.execute(
                query.order_by(order).offset((page - 1) * limit).limit(limit)
            )
        )
        .scalars()
        .all()
    )

    shipment_ids = [s.id for s in shipments]
    brand_ids = {s.brand_id for s in shipments if s.brand_id}
    brand_map: dict[str, str] = {}
    if brand_ids:
        brands = (
            await db.execute(select(Brand).where(Brand.id.in_(brand_ids)))
        ).scalars().all()
        brand_map = {b.id: b.name for b in brands}

    latest_conv_map: dict[str, Conversation] = {}
    if shipment_ids:
        convs = (
            await db.execute(
                select(Conversation)
                .where(Conversation.shipment_id.in_(shipment_ids))
                .order_by(desc(Conversation.created_at))
            )
        ).scalars().all()
        for c in convs:
            if c.shipment_id not in latest_conv_map:
                latest_conv_map[c.shipment_id] = c

    return {
        "items": [
            {
                "id": item.id,
                "awb": item.awb,
                "brand_id": item.brand_id,
                "brand_name": brand_map.get(item.brand_id or "", "Unassigned"),
                "status": item.status,
                "ndr_reason": item.ndr_reason,
                "preferred_language": item.preferred_language,
                "opted_out": item.opted_out,
                "created_at": item.created_at.isoformat(),
                "latest_conversation_id": (
                    latest_conv_map[item.id].id if item.id in latest_conv_map else None
                ),
                "conversation_status": (
                    latest_conv_map[item.id].status
                    if item.id in latest_conv_map
                    else None
                ),
                "human_takeover": (
                    latest_conv_map[item.id].human_takeover
                    if item.id in latest_conv_map
                    else False
                ),
                "latest_activity_at": (
                    latest_conv_map[item.id].created_at.isoformat()
                    if item.id in latest_conv_map
                    else item.created_at.isoformat()
                ),
            }
            for item in shipments
        ],
        "page": page,
        "limit": limit,
        "total": total,
    }


@app.get("/api/operations/shipments/{shipment_id}")
async def shipment_detail(
    shipment_id: str,
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    shipment = await db.scalar(
        select(Shipment).where(
            Shipment.id == shipment_id,
            Shipment.tenant_id == tenant_id,
        )
    )
    if not shipment:
        raise HTTPException(404, "Shipment not found")
    brand = await db.get(Brand, shipment.brand_id) if shipment.brand_id else None
    conversations = (
        await db.execute(
            select(Conversation)
            .where(Conversation.shipment_id == shipment.id)
            .order_by(desc(Conversation.created_at))
        )
    ).scalars().all()
    actions = (
        await db.execute(
            select(TMSAction)
            .where(TMSAction.shipment_id == shipment.id)
            .order_by(desc(TMSAction.updated_at))
        )
    ).scalars().all()
    return {
        "id": shipment.id,
        "awb": shipment.awb,
        "brand_id": shipment.brand_id,
        "brand_name": brand.name if brand else "Unassigned",
        "status": shipment.status,
        "ndr_reason": shipment.ndr_reason,
        "preferred_language": shipment.preferred_language,
        "opted_out": shipment.opted_out,
        "created_at": shipment.created_at.isoformat(),
        "conversations": [
            {
                "id": c.id,
                "status": c.status,
                "language": c.language,
                "human_takeover": c.human_takeover,
                "reminder_count": c.reminder_count,
                "created_at": c.created_at.isoformat(),
                "resolved_at": c.resolved_at.isoformat() if c.resolved_at else None,
            }
            for c in conversations
        ],
        "actions": [
            {
                "id": a.id,
                "action_type": a.action_type,
                "status": a.status,
                "retry_count": a.retry_count,
                "payload_summary": _safe_pending_payload(a.payload),
                "updated_at": a.updated_at.isoformat(),
            }
            for a in actions
        ],
    }


@app.post("/api/operations/shipments/{shipment_id}/start-conversation")
async def start_shipment_conversation(
    shipment_id: str,
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    shipment = await db.scalar(
        select(Shipment).where(
            Shipment.id == shipment_id,
            Shipment.tenant_id == tenant_id,
        )
    )
    if not shipment:
        raise HTTPException(404, "Shipment not found")
    if shipment.opted_out:
        raise HTTPException(409, "Customer has opted out of outreach")
    # Reuse stored encrypted TMS credential from prior conversation on this tenant
    prior_conv = await db.scalar(
        select(Conversation)
        .join(Shipment, Shipment.id == Conversation.shipment_id)
        .where(
            Shipment.tenant_id == tenant_id,
            Conversation.encrypted_tms_credential.is_not(None),
        )
        .order_by(desc(Conversation.created_at))
        .limit(1)
    )
    credential = None
    if prior_conv and prior_conv.encrypted_tms_credential:
        try:
            candidate = decrypt_credential(prior_conv.encrypted_tms_credential)
            if tenant_fingerprint(candidate) == tenant_id:
                credential = candidate
        except CredentialConfigurationError:
            credential = None
    if not credential and settings.demo_tms_api_key:
        try:
            if tenant_fingerprint(settings.demo_tms_api_key) == tenant_id:
                credential = settings.demo_tms_api_key
        except CredentialConfigurationError:
            credential = None
    if not credential:
        raise HTTPException(
            409,
            "No tenant TMS credential available to start outreach for this shipment",
        )
    try:
        conversation_id, messages = await conversation_service.initialize(
            shipment.awb, credential
        )
    except httpx.HTTPError as exc:
        raise HTTPException(502, "TMS shipment lookup failed") from exc
    except TMSContractError as exc:
        raise HTTPException(
            502, "TMS shipment response did not match the contract"
        ) from exc
    return {
        "conversation_id": conversation_id,
        "messages": [{"text": m} for m in messages],
    }


@app.get("/api/operations/conversations")
async def list_conversations(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
    status: str | None = None,
    language: str | None = None,
    human_takeover: bool | None = None,
    search: str | None = None,
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    query = (
        select(Conversation, Shipment)
        .join(Shipment, Shipment.id == Conversation.shipment_id)
        .where(Shipment.tenant_id == tenant_id)
    )
    if status:
        query = query.where(Conversation.status == status)
    if language:
        query = query.where(Conversation.language == language)
    if human_takeover is not None:
        query = query.where(Conversation.human_takeover == human_takeover)
    if search:
        query = query.where(Shipment.awb.ilike(f"%{search.strip()}%"))

    total = (
        await db.execute(select(func.count()).select_from(query.subquery()))
    ).scalar_one()
    rows = (
        await db.execute(
            query.order_by(desc(Conversation.created_at))
            .offset((page - 1) * limit)
            .limit(limit)
        )
    ).all()

    items = []
    for conv, ship in rows:
        state = conv.state or {}
        items.append(
            {
                "id": conv.id,
                "shipment_id": ship.id,
                "awb": ship.awb,
                "ndr_reason": ship.ndr_reason,
                "shipment_status": ship.status,
                "language": conv.language,
                "status": conv.status,
                "human_takeover": conv.human_takeover,
                "opted_out": ship.opted_out,
                "reminder_count": conv.reminder_count,
                "pending_action": state.get("pending_action"),
                "confirmation_received": bool(state.get("confirmation_received")),
                "created_at": conv.created_at.isoformat(),
                "resolved_at": conv.resolved_at.isoformat() if conv.resolved_at else None,
            }
        )
    return {"items": items, "page": page, "limit": limit, "total": total}


@app.get("/api/operations/conversations/{conversation_id}")
async def conversation_details(
    conversation_id: str,
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    conversation = await db.scalar(
        select(Conversation)
        .join(Shipment, Shipment.id == Conversation.shipment_id)
        .where(
            Conversation.id == conversation_id,
            Shipment.tenant_id == tenant_id,
        )
    )
    if not conversation:
        raise HTTPException(404, "Conversation not found")
    shipment = await db.get(Shipment, conversation.shipment_id)
    brand = (
        await db.get(Brand, shipment.brand_id)
        if shipment and shipment.brand_id
        else None
    )
    messages = (
        (
            await db.execute(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.created_at)
            )
        )
        .scalars()
        .all()
    )
    active_action = await db.scalar(
        select(TMSAction)
        .where(
            TMSAction.shipment_id == conversation.shipment_id,
            TMSAction.status.in_(("pending", "executing", "uncertain")),
        )
        .order_by(desc(TMSAction.updated_at))
        .limit(1)
    )
    voice_calls = (
        await db.execute(
            select(VoiceCall)
            .where(VoiceCall.conversation_id == conversation_id)
            .order_by(desc(VoiceCall.created_at))
        )
    ).scalars().all()
    state = conversation.state or {}
    return {
        "id": conversation.id,
        "shipment_id": conversation.shipment_id,
        "awb": shipment.awb if shipment else None,
        "ndr_reason": shipment.ndr_reason if shipment else None,
        "shipment_status": shipment.status if shipment else None,
        "brand_name": brand.name if brand else "Unassigned",
        "language": conversation.language,
        "status": conversation.status,
        "human_takeover": conversation.human_takeover,
        "opted_out": bool(shipment and shipment.opted_out),
        "reminder_count": conversation.reminder_count,
        "reminder_due_at": (
            conversation.reminder_due_at.isoformat()
            if conversation.reminder_due_at
            else None
        ),
        "pending_action": state.get("pending_action"),
        "pending_payload": _safe_pending_payload(state.get("pending_payload")),
        "confirmation_received": bool(state.get("confirmation_received")),
        "intent": state.get("intent"),
        "validation_errors": state.get("validation_errors") or [],
        "payment_link": state.get("payment_link"),
        "active_action": (
            {
                "id": active_action.id,
                "action_type": active_action.action_type,
                "status": active_action.status,
                "updated_at": active_action.updated_at.isoformat(),
            }
            if active_action
            else None
        ),
        "voice_calls": [
            {
                "id": vc.id,
                "status": vc.status,
                "simulated": vc.simulated,
                "outcome": vc.outcome,
                "language": vc.language,
                "created_at": vc.created_at.isoformat(),
            }
            for vc in voice_calls
        ],
        "messages": [
            {
                "id": message.id,
                "sender": message.sender,
                "text": message.content,
                "created_at": message.created_at.isoformat(),
            }
            for message in messages
        ],
    }


@app.post("/api/operations/conversations/{conversation_id}/takeover")
async def takeover(
    conversation_id: str,
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    conversation = await db.scalar(
        select(Conversation)
        .join(Shipment, Shipment.id == Conversation.shipment_id)
        .where(
            Conversation.id == conversation_id,
            Shipment.tenant_id == tenant_id,
        )
        .with_for_update()
    )
    if not conversation:
        raise HTTPException(404, "Conversation not found")
    if conversation.status in {"resolved", "opted_out", "closed"}:
        raise HTTPException(409, "Conversation is already closed")
    active_action = await db.scalar(
        select(TMSAction.id).where(
            TMSAction.shipment_id == conversation.shipment_id,
            TMSAction.status.in_(("pending", "executing", "uncertain")),
        )
    )
    if active_action:
        raise HTTPException(
            409, "An unresolved TMS action must be reconciled before takeover"
        )
    conversation.human_takeover = True
    conversation.status = "escalated"
    conversation.reminder_due_at = None
    conversation.processing_started_at = None
    await db.execute(
        update(Reminder)
        .where(
            Reminder.conversation_id == conversation_id,
            Reminder.status == "queued",
        )
        .values(status="cancelled")
    )
    db.add(
        TimelineEvent(
            shipment_id=conversation.shipment_id,
            event_type="HUMAN_TAKEOVER",
            description="Operator took over conversation; AI automation paused",
            details={"conversation_id": conversation_id},
        )
    )
    await db.commit()
    return {"conversation_id": conversation_id, "human_takeover": True}


@app.post("/api/operations/conversations/{conversation_id}/reply")
async def human_reply(
    conversation_id: str,
    request: HumanReplyRequest,
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    conversation = await db.scalar(
        select(Conversation)
        .join(Shipment, Shipment.id == Conversation.shipment_id)
        .where(
            Conversation.id == conversation_id,
            Shipment.tenant_id == tenant_id,
        )
        .with_for_update()
    )
    if not conversation:
        raise HTTPException(404, "Conversation not found")
    if not conversation.human_takeover:
        raise HTTPException(409, "Human takeover is not active")
    message = Message(
        conversation_id=conversation_id,
        sender="human",
        content=conversation_service._mask_for_storage(request.text),
    )
    db.add(message)
    db.add(
        TimelineEvent(
            shipment_id=conversation.shipment_id,
            event_type="HUMAN_REPLY",
            description="Operator reply persisted for customer conversation",
            details={"conversation_id": conversation_id, "delivery_status": "persisted_not_delivered"},
        )
    )
    conversation.reminder_due_at = None
    await db.commit()
    return {
        "conversation_id": conversation_id,
        "message_id": message.id,
        "status": "persisted_not_delivered",
    }


@app.post("/api/operations/conversations/{conversation_id}/resume")
async def resume(
    conversation_id: str,
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    conversation = await db.scalar(
        select(Conversation)
        .join(Shipment, Shipment.id == Conversation.shipment_id)
        .where(
            Conversation.id == conversation_id,
            Shipment.tenant_id == tenant_id,
        )
        .with_for_update()
    )
    if not conversation:
        raise HTTPException(404, "Conversation not found")
    if conversation.status in {"resolved", "opted_out", "closed"}:
        raise HTTPException(409, "Closed conversations cannot resume AI")
    active_action = await db.scalar(
        select(TMSAction.id).where(
            TMSAction.shipment_id == conversation.shipment_id,
            TMSAction.status.in_(("pending", "executing", "uncertain")),
        )
    )
    if active_action:
        raise HTTPException(
            409, "An unresolved TMS action must be reconciled before resuming"
        )
    state = dict(conversation.state or {})
    state["confirmation_received"] = False
    state["pending_action"] = None
    state["pending_payload"] = {}
    conversation.state = state
    conversation.human_takeover = False
    conversation.status = "active"
    conversation.processing_started_at = None
    conversation.reminder_due_at = datetime.now(UTC) + timedelta(
        minutes=settings.reminder_interval_minutes
    )
    db.add(
        TimelineEvent(
            shipment_id=conversation.shipment_id,
            event_type="AI_RESUMED",
            description="Operator resumed AI handling with pending confirmations cleared",
            details={"conversation_id": conversation_id},
        )
    )
    await db.commit()
    return {"conversation_id": conversation_id, "human_takeover": False}


@app.post("/api/operations/conversations/{conversation_id}/resolve")
async def resolve_conversation(
    conversation_id: str,
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    conversation = await db.scalar(
        select(Conversation)
        .join(Shipment, Shipment.id == Conversation.shipment_id)
        .where(
            Conversation.id == conversation_id,
            Shipment.tenant_id == tenant_id,
        )
        .with_for_update()
    )
    if not conversation:
        raise HTTPException(404, "Conversation not found")
    if conversation.status in {"resolved", "opted_out", "closed"}:
        raise HTTPException(409, "Conversation is already closed")
    conversation.status = "resolved"
    conversation.human_takeover = False
    conversation.resolved_at = datetime.now(UTC)
    conversation.reminder_due_at = None
    await db.execute(
        update(Reminder)
        .where(
            Reminder.conversation_id == conversation_id,
            Reminder.status == "queued",
        )
        .values(status="cancelled")
    )
    db.add(
        TimelineEvent(
            shipment_id=conversation.shipment_id,
            event_type="CONVERSATION_RESOLVED",
            description="Conversation manually resolved by operator",
            details={"conversation_id": conversation_id, "resolved_by": "operator"},
        )
    )
    await db.commit()
    return {"conversation_id": conversation_id, "status": "resolved"}


@app.post("/api/operations/conversations/{conversation_id}/voice-escalation")
async def trigger_voice_escalation(
    conversation_id: str,
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    conversation = await db.scalar(
        select(Conversation)
        .join(Shipment, Shipment.id == Conversation.shipment_id)
        .where(
            Conversation.id == conversation_id,
            Shipment.tenant_id == tenant_id,
        )
        .with_for_update()
    )
    if not conversation:
        raise HTTPException(404, "Conversation not found")
    shipment = await db.get(Shipment, conversation.shipment_id)
    if shipment is None:
        raise HTTPException(404, "Shipment not found")
    existing_call = await db.scalar(
        select(VoiceCall.id).where(
            VoiceCall.conversation_id == conversation_id,
            VoiceCall.call_number == 1,
        )
    )
    if existing_call:
        raise HTTPException(409, "Voice escalation call has already been attempted")
    try:
        result = await voice_adapter.place_escalation_call(
            language=conversation.language,
            ndr_reason=shipment.ndr_reason,
            opted_out=shipment.opted_out,
            reminder_count=conversation.reminder_count,
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    call = VoiceCall(
        conversation_id=conversation_id,
        shipment_id=shipment.id,
        call_number=1,
        language=conversation.language,
        provider=result.provider,
        simulated=result.simulated,
        status=result.status,
        outcome=result.outcome,
        transcript_summary=result.transcript_summary,
    )
    db.add(call)
    db.add(
        TimelineEvent(
            shipment_id=shipment.id,
            event_type="VOICE_ESCALATION_SIMULATED" if result.simulated else "VOICE_ESCALATION",
            description=(
                "Simulated outbound voice escalation logged (no real call placed)"
                if result.simulated
                else "Outbound voice escalation placed"
            ),
            details={
                "conversation_id": conversation_id,
                "language": conversation.language,
                "simulated": result.simulated,
                "outcome": result.outcome,
            },
        )
    )
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "Duplicate voice escalation blocked") from exc
    return {
        "call_id": call.id,
        "conversation_id": conversation_id,
        "simulated": call.simulated,
        "status": call.status,
        "outcome": call.outcome,
        "transcript_summary": call.transcript_summary,
    }


@app.get("/api/operations/voice-calls")
async def list_voice_calls(
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    rows = (
        await db.execute(
            select(VoiceCall, Shipment)
            .join(Shipment, Shipment.id == VoiceCall.shipment_id)
            .where(Shipment.tenant_id == tenant_id)
            .order_by(desc(VoiceCall.created_at))
            .limit(100)
        )
    ).all()
    return {
        "items": [
            {
                "id": vc.id,
                "conversation_id": vc.conversation_id,
                "shipment_id": vc.shipment_id,
                "awb": ship.awb,
                "language": vc.language,
                "provider": vc.provider,
                "simulated": vc.simulated,
                "status": vc.status,
                "outcome": vc.outcome,
                "created_at": vc.created_at.isoformat(),
            }
            for vc, ship in rows
        ]
    }


@app.get("/api/operations/escalations")
async def escalation_queue(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=50),
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    base = (
        select(Conversation, Shipment)
        .join(Shipment, Shipment.id == Conversation.shipment_id)
        .where(
            Conversation.status == "escalated",
            Shipment.tenant_id == tenant_id,
        )
    )
    total = (
        await db.execute(select(func.count()).select_from(base.subquery()))
    ).scalar_one()
    rows = (
        await db.execute(
            base.order_by(Conversation.created_at)
            .offset((page - 1) * limit)
            .limit(limit)
        )
    ).all()
    return {
        "items": [
            {
                "conversation_id": item.id,
                "shipment_id": item.shipment_id,
                "awb": ship.awb,
                "ndr_reason": ship.ndr_reason,
                "reminder_count": item.reminder_count,
                "language": item.language,
                "created_at": item.created_at.isoformat(),
            }
            for item, ship in rows
        ],
        "page": page,
        "limit": limit,
        "total": total,
    }


@app.get("/api/operations/actions/uncertain")
async def uncertain_actions(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=50),
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    base = (
        select(TMSAction, Shipment)
        .join(Shipment, Shipment.id == TMSAction.shipment_id)
        .where(
            TMSAction.status == "uncertain",
            Shipment.tenant_id == tenant_id,
        )
    )
    total = (
        await db.execute(select(func.count()).select_from(base.subquery()))
    ).scalar_one()
    rows = (
        await db.execute(
            base.order_by(TMSAction.updated_at)
            .offset((page - 1) * limit)
            .limit(limit)
        )
    ).all()
    return {
        "items": [
            {
                "id": item.id,
                "shipment_id": item.shipment_id,
                "awb": ship.awb,
                "action_type": item.action_type,
                "status": item.status,
                "retry_count": item.retry_count,
                "updated_at": item.updated_at.isoformat(),
            }
            for item, ship in rows
        ],
        "page": page,
        "limit": limit,
        "total": total,
    }


@app.post("/api/operations/actions/{action_id}/reconcile")
async def reconcile_action(
    action_id: str,
    tenant_id: str = Depends(require_operations),
):
    try:
        return await action_executor.reconcile_uncertain(action_id, tenant_id)
    except ActionNotFound as exc:
        raise HTTPException(status_code=404, detail="Action not found") from exc
    except ActionConflict as exc:
        raise HTTPException(
            status_code=409, detail="Action cannot be reconciled"
        ) from exc
    except (httpx.HTTPError, TMSContractError) as exc:
        raise HTTPException(
            status_code=502, detail="TMS state could not be checked"
        ) from exc


@app.get("/api/operations/brands")
async def list_brands(
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    brands = (
        await db.execute(
            select(Brand).where(Brand.tenant_id == tenant_id).order_by(Brand.name)
        )
    ).scalars().all()
    counts_rows = (
        await db.execute(
            select(Shipment.brand_id, func.count())
            .where(Shipment.tenant_id == tenant_id)
            .group_by(Shipment.brand_id)
        )
    ).all()
    counts = {bid: cnt for bid, cnt in counts_rows}
    return {
        "items": [
            {
                "id": b.id,
                "name": b.name,
                "tone": b.tone,
                "supported_languages": b.supported_languages,
                "allowed_actions": b.allowed_actions,
                "reminder_interval_minutes": b.reminder_interval_minutes,
                "messaging_preferences": b.messaging_preferences or {},
                "shipment_count": counts.get(b.id, 0),
            }
            for b in brands
        ]
    }


@app.put("/api/operations/brands/{brand_id}")
async def update_brand(
    brand_id: str,
    request: BrandConfigRequest,
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    brand = await db.scalar(
        select(Brand).where(
            Brand.id == brand_id,
            Brand.tenant_id == tenant_id,
        )
    )
    if not brand:
        raise HTTPException(404, "Brand not found")
    brand.tone = request.tone
    brand.supported_languages = request.supported_languages
    brand.allowed_actions = request.allowed_actions
    brand.reminder_interval_minutes = request.reminder_interval_minutes
    brand.messaging_preferences = request.messaging_preferences
    await db.commit()
    return {
        "brand_id": brand.id,
        "name": brand.name,
        "tone": brand.tone,
        "supported_languages": brand.supported_languages,
        "allowed_actions": brand.allowed_actions,
        "reminder_interval_minutes": brand.reminder_interval_minutes,
        "messaging_preferences": brand.messaging_preferences or {},
    }


@app.get("/api/operations/shipments/{shipment_id}/timeline")
async def shipment_timeline(
    shipment_id: str,
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    shipment = await db.scalar(
        select(Shipment).where(
            Shipment.id == shipment_id,
            Shipment.tenant_id == tenant_id,
        )
    )
    if not shipment:
        raise HTTPException(404, "Shipment not found")
    events = (
        (
            await db.execute(
                select(TimelineEvent)
                .where(TimelineEvent.shipment_id == shipment_id)
                .order_by(TimelineEvent.created_at)
            )
        )
        .scalars()
        .all()
    )
    conversation = await db.scalar(
        select(Conversation)
        .where(Conversation.shipment_id == shipment_id)
        .order_by(desc(Conversation.created_at))
        .limit(1)
    )
    provider_timeline = None
    if conversation and conversation.encrypted_tms_credential:
        try:
            credential = decrypt_credential(conversation.encrypted_tms_credential)
        except CredentialConfigurationError as exc:
            raise HTTPException(
                status_code=503,
                detail="Stored TMS credential is unavailable",
            ) from exc
        client = TMSClient(api_key=credential)
        try:
            provider_timeline = await client.get_timeline(shipment.awb)
        except (httpx.HTTPError, TMSContractError) as exc:
            raise HTTPException(
                status_code=502,
                detail="TMS shipment timeline could not be verified",
            ) from exc
        finally:
            await client.close()
    return {
        "shipment_id": shipment_id,
        "awb": shipment.awb,
        "status": shipment.status,
        "provider_timeline": provider_timeline,
        "events": [
            {
                "id": event.id,
                "event_type": event.event_type,
                "description": event.description,
                "details": event.details,
                "created_at": event.created_at.isoformat(),
            }
            for event in events
        ],
    }


@app.get("/api/operations/pincodes/{pincode}")
async def check_pincode_serviceability(
    pincode: str,
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    import re

    valid_format = bool(re.fullmatch(r"[1-9][0-9]{5}", pincode))
    if not valid_format:
        return {
            "pincode": pincode,
            "valid_format": False,
            "serviceable": False,
            "simulated": settings.tms_use_mock,
            "reason": "Invalid Indian pincode format (must be 6 digits starting with 1-9)",
        }
    key = await _tenant_tms_credential(db, tenant_id)
    client = TMSClient(api_key=key)
    try:
        return await client.check_pincode(pincode)
    except (httpx.HTTPError, TMSContractError) as exc:
        raise HTTPException(
            502, "Serviceability provider unavailable"
        ) from exc
    finally:
        await client.close()


@app.get("/api/operations/metrics")
async def metrics(
    date_from: str | None = None,
    date_to: str | None = None,
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    shipment_query = select(Shipment).where(Shipment.tenant_id == tenant_id)
    conversation_query = (
        select(Conversation)
        .join(Shipment, Shipment.id == Conversation.shipment_id)
        .where(Shipment.tenant_id == tenant_id)
    )
    try:
        if date_from:
            dt_from = datetime.fromisoformat(date_from)
            if dt_from.tzinfo is None:
                dt_from = dt_from.replace(tzinfo=UTC)
            shipment_query = shipment_query.where(Shipment.created_at >= dt_from)
            conversation_query = conversation_query.where(Conversation.created_at >= dt_from)
        if date_to:
            dt_to = datetime.fromisoformat(date_to)
            if dt_to.tzinfo is None:
                dt_to = dt_to.replace(tzinfo=UTC)
            shipment_query = shipment_query.where(Shipment.created_at <= dt_to)
            conversation_query = conversation_query.where(Conversation.created_at <= dt_to)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid date range") from exc

    shipments = (await db.execute(shipment_query)).scalars().all()
    brands = (
        await db.execute(select(Brand).where(Brand.tenant_id == tenant_id))
    ).scalars().all()
    brand_map = {b.id: b.name for b in brands}

    conversations = (await db.execute(conversation_query)).scalars().all()
    actions = (
        await db.execute(
            select(TMSAction)
            .join(Shipment, Shipment.id == TMSAction.shipment_id)
            .where(Shipment.tenant_id == tenant_id)
        )
    ).scalars().all()
    voice_calls_count = (
        await db.execute(
            select(func.count())
            .select_from(VoiceCall)
            .join(Shipment, Shipment.id == VoiceCall.shipment_id)
            .where(Shipment.tenant_id == tenant_id)
        )
    ).scalar_one()

    contacted = (
        await db.execute(
            select(func.count(func.distinct(Conversation.shipment_id)))
            .join(Message, Message.conversation_id == Conversation.id)
            .join(Shipment, Shipment.id == Conversation.shipment_id)
            .where(
                Message.sender == "customer",
                Shipment.tenant_id == tenant_id,
            )
        )
    ).scalar_one()

    statuses = [c.status for c in conversations]
    durations = [
        (item.resolved_at - item.created_at).total_seconds() / 60
        for item in conversations
        if item.resolved_at is not None
    ]

    reason_counts = Counter(s.ndr_reason for s in shipments)
    lang_counts = Counter(c.language for c in conversations)
    status_counts = Counter(statuses)
    brand_counts: dict[str, dict] = {}
    for s in shipments:
        bname = brand_map.get(s.brand_id or "", "Unassigned")
        bucket = brand_counts.setdefault(
            bname, {"brand": bname, "total": 0, "pending": 0, "rescued_actions": 0, "rto": 0}
        )
        bucket["total"] += 1
        if s.status in {"NDR_PENDING", "pending"}:
            bucket["pending"] += 1
        if s.status == "RTO_CONFIRMED":
            bucket["rto"] += 1
        if s.status in {"REATTEMPT_SCHEDULED", "ADDRESS_UPDATED", "PREPAID_REQUESTED"}:
            bucket["rescued_actions"] += 1

    # Resolution trend grouped by date (IST-friendly UTC ISO day)
    trend_map: dict[str, dict] = {}
    for c in conversations:
        day = c.created_at.strftime("%Y-%m-%d")
        bucket = trend_map.setdefault(day, {"date": day, "started": 0, "resolved": 0, "escalated": 0})
        bucket["started"] += 1
        if c.status == "resolved":
            bucket["resolved"] += 1
        if c.status == "escalated":
            bucket["escalated"] += 1

    recent_events = (
        await db.execute(
            select(TimelineEvent, Shipment)
            .join(Shipment, Shipment.id == TimelineEvent.shipment_id)
            .where(Shipment.tenant_id == tenant_id)
            .order_by(desc(TimelineEvent.created_at))
            .limit(12)
        )
    ).all()

    reattempts = sum(
        1 for a in actions if a.action_type == "reschedule" and a.status == "completed"
    )
    address_updates = sum(
        1 for a in actions if a.action_type == "update_address" and a.status == "completed"
    )
    prepaid_switches = sum(
        1 for a in actions if a.action_type == "switch_prepaid" and a.status == "completed"
    )
    confirmed_rtos = sum(
        1 for a in actions if a.action_type == "confirm_rto" and a.status == "completed"
    )
    uncertain_count = sum(1 for a in actions if a.status == "uncertain")
    rescued_candidates = reattempts + address_updates + prepaid_switches

    return {
        "total_ndr_shipments": len(shipments),
        "contacted_shipments": contacted,
        "resolved_conversations": statuses.count("resolved"),
        "reattempts_scheduled": reattempts,
        "address_updates_completed": address_updates,
        "prepaid_conversions": prepaid_switches,
        "confirmed_rtos": confirmed_rtos,
        "opt_outs": statuses.count("opted_out"),
        "pending_shipments": sum(
            1 for s in shipments if s.status in {"NDR_PENDING", "pending"}
        ),
        "escalated_conversations": statuses.count("escalated"),
        "uncertain_actions": uncertain_count,
        "median_resolution_minutes": round(median(durations), 2) if durations else None,
        "average_resolution_minutes": round(mean(durations), 2) if durations else None,
        "rescue_actions_initiated": len(actions),
        "actual_rescued_percentage": None,
        "actual_rescued_note": (
            "Actual delivery completion outcomes are not yet synced from the courier app; "
            "scheduled re-attempts are reported separately."
        ),
        "ndr_reason_distribution": [
            {"name": k, "value": v} for k, v in reason_counts.most_common()
        ],
        "conversation_status_distribution": [
            {"name": k, "value": v} for k, v in status_counts.most_common()
        ],
        "language_distribution": [
            {"name": k, "value": v} for k, v in lang_counts.most_common()
        ],
        "brand_breakdown": sorted(
            brand_counts.values(), key=lambda x: x["total"], reverse=True
        ),
        "resolution_trend": sorted(trend_map.values(), key=lambda x: x["date"]),
        "recent_activity": [
            {
                "id": ev.id,
                "shipment_id": ship.id,
                "awb": ship.awb,
                "event_type": ev.event_type,
                "description": ev.description,
                "created_at": ev.created_at.isoformat(),
            }
            for ev, ship in recent_events
        ],
        "cost_analytics": _estimate_costs(
            total_conversations=len(conversations),
            total_actions=len(actions),
            rescued_candidates=rescued_candidates,
            voice_calls_count=voice_calls_count,
        ),
        "data_freshness": datetime.now(UTC).isoformat(),
    }


@app.get("/api/operations/system/health")
async def system_health(
    db=Depends(get_db),
    tenant_id: str = Depends(require_operations),
):
    db_connected = False
    try:
        await db.execute(text("SELECT 1"))
        db_connected = True
    except (SQLAlchemyError, OSError):
        db_connected = False

    pending_actions = (
        await db.execute(
            select(func.count())
            .select_from(TMSAction)
            .join(Shipment, Shipment.id == TMSAction.shipment_id)
            .where(
                Shipment.tenant_id == tenant_id,
                TMSAction.status.in_(("pending", "executing")),
            )
        )
    ).scalar_one()
    uncertain_count = (
        await db.execute(
            select(func.count())
            .select_from(TMSAction)
            .join(Shipment, Shipment.id == TMSAction.shipment_id)
            .where(
                Shipment.tenant_id == tenant_id,
                TMSAction.status == "uncertain",
            )
        )
    ).scalar_one()
    recent_failures = (
        await db.execute(
            select(TimelineEvent)
            .join(Shipment, Shipment.id == TimelineEvent.shipment_id)
            .where(
                Shipment.tenant_id == tenant_id,
                TimelineEvent.event_type.in_(
                    ("TMS_ACTION_UNCERTAIN", "VALIDATION_FAILED")
                ),
            )
            .order_by(desc(TimelineEvent.created_at))
            .limit(10)
        )
    ).scalars().all()

    # Check active mock TMS health without leaking credentials
    mock_status = "unknown"
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            r = await client.get(f"{settings.tms_mock_url.rstrip('/')}/health")
            mock_status = "healthy" if r.status_code == 200 else f"http_{r.status_code}"
    except httpx.HTTPError:
        mock_status = "unreachable"

    key_count = len(settings.evaluation_credential_encryption_keys) or (
        1 if settings.evaluation_credential_encryption_key else 0
    )

    return {
        "backend_status": "healthy",
        "version": settings.app_version,
        "environment": settings.app_env,
        "database_connected": db_connected,
        "active_tms_provider": "mock" if settings.tms_use_mock else "official",
        "mock_tms_status": mock_status,
        "official_sandbox_status": "BLOCKED",
        "official_sandbox_note": (
            "DNS resolution failed for d1koyi9gmfyw6w.cloudfront.net; "
            "mock integration is NOT verified official connectivity."
        ),
        "llm_provider": "gemini",
        "llm_model": settings.llm_model,
        "llm_configured": bool(settings.google_api_key),
        "llm_status": llm_health["last_status"],
        "llm_last_checked_at": llm_health["last_checked_at"],
        "llm_last_error": llm_health["last_error"],
        "encryption_keyring_count": key_count,
        "fingerprint_key_configured": bool(settings.tenant_fingerprint_key),
        "pending_actions": pending_actions,
        "uncertain_actions": uncertain_count,
        "scheduler": scheduler_health,
        "voice_provider": settings.voice_provider,
        "voice_simulated": settings.voice_provider == "simulated",
        "recent_errors": [
            {
                "event_type": ev.event_type,
                "description": ev.description,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in recent_failures
        ],
        "checked_at": datetime.now(UTC).isoformat(),
    }


@app.get("/api/operations/evaluations")
async def list_evaluations(
    tenant_id: str = Depends(require_operations),
):
    reports = []
    if REPORTS_DIR.exists():
        for path in sorted(REPORTS_DIR.glob("*.json"), reverse=True):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                reports.append(
                    {
                        "name": path.name,
                        "data": data,
                    }
                )
            except (OSError, json.JSONDecodeError) as exc:
                logger.warning("Skipping unreadable evaluation report %s (%s)", path.name, type(exc).__name__)
                continue
    return {"reports": reports}


@app.get("/api/operations/evaluations/{report_name}/download")
async def download_evaluation(
    report_name: str,
    tenant_id: str = Depends(require_operations),
):
    # Prevent path traversal strictly
    safe_name = Path(report_name).name
    if safe_name != report_name or not safe_name.endswith((".json", ".csv", ".md")):
        raise HTTPException(400, "Invalid report filename")
    path = (REPORTS_DIR / safe_name).resolve()
    if not path.is_relative_to(REPORTS_DIR.resolve()) or not path.exists():
        raise HTTPException(404, "Report not found")
    return FileResponse(path, filename=safe_name)
