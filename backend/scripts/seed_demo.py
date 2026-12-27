"""Create idempotent synthetic demonstration records for one configured tenant."""

import argparse
import asyncio
import secrets
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import func, select, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.credentials import tenant_fingerprint
from app.core.customer_auth import hash_customer_password
from app.core.database import database_url_options
from app.integrations.tms_registry import configured_tms_provider
from app.models.entities import (
    Brand,
    Conversation,
    Customer,
    Message,
    Shipment,
    TimelineEvent,
    TMSAction,
    VoiceCall,
)

SHIPMENT_COUNT = 2_000
CUSTOMER_COUNT = 400
SHIPMENT_PREFIX = "SYNTH-DEMO-"
CUSTOMER_EMAIL_DOMAIN = "synthetic.local"
LANGUAGES = ("en", "hi", "hinglish", "ta")
REASONS = (
    "CUSTOMER_NOT_REACHABLE",
    "ADDRESS_ISSUE",
    "FUTURE_DELIVERY_REQUESTED",
    "CUSTOMER_REFUSED",
    "COD_NOT_READY",
)
BRANDS = ("Northstar Retail", "FreshKart", "UrbanHome", "StyleBox", "BabyNest")
DELIVERY_AGENTS = (
    ("agent-01", "Aarav Shah", "Mumbai"),
    ("agent-02", "Diya Nair", "Bengaluru"),
    ("agent-03", "Kabir Iyer", "Chennai"),
    ("agent-04", "Meera Singh", "Delhi"),
    ("agent-05", "Ishaan Rao", "Hyderabad"),
    ("agent-06", "Anaya Das", "Kolkata"),
    ("agent-07", "Vihaan Patel", "Ahmedabad"),
    ("agent-08", "Saanvi Joshi", "Pune"),
    ("agent-09", "Arjun Menon", "Kochi"),
    ("agent-10", "Myra Kapoor", "Jaipur"),
)

AGENT_MESSAGES = {
    "en": "We are arranging another delivery attempt for your shipment.",
    "hi": "हम आपके शिपमेंट की डिलीवरी का एक और प्रयास व्यवस्थित कर रहे हैं।",
    "hinglish": "Hum aapke shipment ki delivery ka ek aur attempt arrange kar rahe hain.",
    "ta": "உங்கள் பார்சலுக்கான மற்றொரு விநியோக முயற்சியை ஏற்பாடு செய்கிறோம்.",
}
CUSTOMER_MESSAGES = {
    "en": "Please arrange delivery at a convenient time.",
    "hi": "कृपया सुविधाजनक समय पर डिलीवरी की व्यवस्था करें।",
    "hinglish": "Kripya convenient time par delivery arrange karein.",
    "ta": "வசதியான நேரத்தில் விநியோகத்தை ஏற்பாடு செய்யவும்.",
}


@dataclass(frozen=True)
class ShipmentScenario:
    shipment_status: str
    conversation_status: str
    action_type: str | None = None
    opted_out: bool = False


def _scenario_for(index: int) -> ShipmentScenario:
    position = (index - 1) % 100
    if position < 5:
        return ShipmentScenario("REATTEMPT_SCHEDULED", "resolved", "reschedule")
    if position < 10:
        return ShipmentScenario("ADDRESS_UPDATED", "resolved", "update_address")
    if position < 15:
        return ShipmentScenario("PREPAID_REQUESTED", "resolved", "switch_prepaid")
    if position < 18:
        return ShipmentScenario("RTO_CONFIRMED", "resolved", "confirm_rto")
    if position < 23:
        return ShipmentScenario("NDR_PENDING", "escalated")
    if position < 28:
        return ShipmentScenario("OPTED_OUT", "opted_out", opted_out=True)
    return ShipmentScenario("NDR_PENDING", "active")


def _stable_id(tenant_id: str, entity: str, key: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"dellivery-demo:{tenant_id}:{entity}:{key}"))


def _configured_tenant_id() -> str:
    tenant_key = (settings.demo_tms_api_key or settings.tms_api_key).strip()
    if not tenant_key:
        raise RuntimeError("Set DEMO_TMS_API_KEY or TMS_API_KEY before seeding.")

    tenant_id = tenant_fingerprint(tenant_key)
    is_production = settings.app_env.strip().lower() in {"prod", "production"}
    demo_admin_enabled = (
        bool(settings.demo_admin_key.get_secret_value())
        and settings.enable_demo_mode
        and settings.tms_use_mock
        and configured_tms_provider() == "mock"
        and settings.tms_mock_in_process
        and settings.mock_tms_synthetic_only
        and (not is_production or settings.allow_production_mock_tms)
    )
    if tenant_id not in settings.operations_tenant_keys and not demo_admin_enabled:
        raise RuntimeError(
            "The configured demo tenant is not authorized by operations settings."
        )
    return tenant_id


def _validate_target(
    url: URL,
    *,
    use_unpooled: bool,
    expected_host: str | None,
    expected_database: str | None,
    expected_tenant_prefix: str | None,
    tenant_id: str,
) -> None:
    host = (url.host or "").lower()
    is_loopback = host in {"127.0.0.1", "localhost", "::1"}

    if is_loopback:
        if expected_host and expected_host.lower() != host:
            raise ValueError("Resolved database host does not match --expected-host.")
        if expected_database and expected_database != url.database:
            raise ValueError(
                "Resolved database name does not match --expected-database."
            )
        if expected_tenant_prefix and expected_tenant_prefix != tenant_id[:12]:
            raise ValueError(
                "Configured tenant does not match --expected-tenant-prefix."
            )
        return

    if not use_unpooled:
        raise ValueError("Remote demo seeding requires --use-unpooled.")
    if not host.endswith(".neon.tech"):
        raise ValueError("Remote demo seeding is restricted to Neon endpoints.")
    if not expected_host or not expected_database or not expected_tenant_prefix:
        raise ValueError(
            "Remote seeding requires --expected-host, --expected-database, "
            "and --expected-tenant-prefix."
        )
    if expected_host.lower() != host:
        raise ValueError("Resolved database host does not match --expected-host.")
    if expected_database != url.database:
        raise ValueError("Resolved database name does not match --expected-database.")
    if expected_tenant_prefix != tenant_id[:12]:
        raise ValueError(
            "Configured tenant does not match --expected-tenant-prefix."
        )


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Persist the seed. Without this flag, only show the planned inserts.",
    )
    parser.add_argument(
        "--use-unpooled",
        action="store_true",
        help="Use DATABASE_URL_UNPOOLED instead of the runtime DATABASE_URL.",
    )
    parser.add_argument("--expected-host")
    parser.add_argument("--expected-database")
    parser.add_argument("--expected-tenant-prefix")
    return parser.parse_args()


def _customer_email(index: int) -> str:
    return f"customer{index:02d}@{CUSTOMER_EMAIL_DOMAIN}"


def _seed_timestamp(index: int, base_time: datetime) -> datetime:
    maximum_age_seconds = 28 * 24 * 60 * 60
    age_seconds = int((index - 1) * maximum_age_seconds / (SHIPMENT_COUNT - 1))
    return base_time - timedelta(seconds=age_seconds)


async def _insert_missing_records(db, tenant_id: str) -> dict[str, int]:
    added = {
        "brands": 0,
        "customers": 0,
        "shipments": 0,
        "conversations": 0,
        "messages": 0,
        "timeline_events": 0,
        "tms_actions": 0,
        "voice_calls": 0,
    }
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:seed_key), hashtext(:tenant_id))"),
        {"seed_key": "dellivery-demo-seed", "tenant_id": tenant_id},
    )

    brand_rows = (
        await db.execute(
            select(Brand).where(
                Brand.tenant_id == tenant_id,
                Brand.name.in_(BRANDS),
            )
        )
    ).scalars().all()
    brand_map = {brand.name: brand for brand in brand_rows}
    for name in BRANDS:
        if name in brand_map:
            continue
        brand = Brand(
            id=_stable_id(tenant_id, "brand", name),
            tenant_id=tenant_id,
            name=name,
            tone="professional",
            allowed_actions=[
                "reschedule",
                "update_address",
                "confirm_rto",
                "switch_prepaid",
            ],
            supported_languages=list(LANGUAGES),
            reminder_interval_minutes=30,
            messaging_preferences={"synthetic_demo": True},
        )
        db.add(brand)
        brand_map[name] = brand
        added["brands"] += 1

    customer_emails = [_customer_email(index) for index in range(1, CUSTOMER_COUNT + 1)]
    customer_rows = (
        await db.execute(
            select(Customer).where(
                Customer.tenant_id == tenant_id,
                Customer.email.in_(customer_emails),
            )
        )
    ).scalars().all()
    customer_map = {customer.email: customer for customer in customer_rows}
    new_customer_password_hash = hash_customer_password(secrets.token_urlsafe(32))
    for index, email in enumerate(customer_emails, start=1):
        if email in customer_map:
            continue
        customer = Customer(
            id=_stable_id(tenant_id, "customer", email),
            tenant_id=tenant_id,
            email=email,
            password_hash=new_customer_password_hash,
            name=f"Synthetic Customer {index:04d}",
            phone_masked=f"+91-98****{1000 + index:04d}",
        )
        db.add(customer)
        customer_map[email] = customer
        added["customers"] += 1

    awbs = [f"{SHIPMENT_PREFIX}{index:04d}" for index in range(1, SHIPMENT_COUNT + 1)]
    shipment_rows = (
        await db.execute(
            select(Shipment).where(
                Shipment.tenant_id == tenant_id,
                Shipment.awb.in_(awbs),
            )
        )
    ).scalars().all()
    shipment_map = {shipment.awb: shipment for shipment in shipment_rows}
    base_time = datetime.now(UTC) - timedelta(hours=2)
    for index, awb in enumerate(awbs, start=1):
        if awb in shipment_map:
            continue
        scenario = _scenario_for(index)
        brand = brand_map[BRANDS[(index - 1) % len(BRANDS)]]
        customer = customer_map[_customer_email((index - 1) % CUSTOMER_COUNT + 1)]
        shipment = Shipment(
            id=_stable_id(tenant_id, "shipment", awb),
            tenant_id=tenant_id,
            awb=awb,
            brand_id=brand.id,
            customer_id=customer.id,
            ndr_reason=REASONS[(index - 1) % len(REASONS)],
            status=scenario.shipment_status,
            preferred_language=LANGUAGES[(index - 1) % len(LANGUAGES)],
            opted_out=scenario.opted_out,
            created_at=_seed_timestamp(index, base_time),
        )
        db.add(shipment)
        shipment_map[awb] = shipment
        added["shipments"] += 1

    shipment_ids = [shipment_map[awb].id for awb in awbs]
    existing_conversations = (
        await db.execute(
            select(Conversation)
            .where(Conversation.shipment_id.in_(shipment_ids))
            .order_by(Conversation.created_at, Conversation.id)
        )
    ).scalars().all()
    conversation_map: dict[str, Conversation] = {}
    for conversation in existing_conversations:
        conversation_map.setdefault(conversation.shipment_id, conversation)

    for index, awb in enumerate(awbs, start=1):
        shipment = shipment_map[awb]
        if shipment.id in conversation_map:
            continue
        scenario = _scenario_for(index)
        created_at = shipment.created_at
        conversation = Conversation(
            id=_stable_id(tenant_id, "conversation", awb),
            shipment_id=shipment.id,
            language=LANGUAGES[(index - 1) % len(LANGUAGES)],
            status=scenario.conversation_status,
            state={
                "synthetic_demo": True,
                "pending_action": None,
                "confirmation_received": scenario.conversation_status == "resolved",
            },
            human_takeover=index % 35 == 0,
            reminder_count=index % 4,
            created_at=created_at,
            resolved_at=(
                created_at + timedelta(minutes=10 + index % 60)
                if scenario.conversation_status == "resolved"
                else None
            ),
        )
        db.add(conversation)
        conversation_map[shipment.id] = conversation
        added["conversations"] += 1

    conversation_ids = [conversation_map[shipment_id].id for shipment_id in shipment_ids]
    existing_messages = (
        await db.execute(
            select(Message.conversation_id, Message.sender).where(
                Message.conversation_id.in_(conversation_ids)
            )
        )
    ).all()
    message_senders: dict[str, set[str]] = {}
    for conversation_id, sender in existing_messages:
        message_senders.setdefault(conversation_id, set()).add(sender)

    existing_events = (
        await db.execute(
            select(
                TimelineEvent.shipment_id,
                TimelineEvent.event_type,
                TimelineEvent.details,
            ).where(TimelineEvent.shipment_id.in_(shipment_ids))
        )
    ).all()
    synthetic_event_types: set[tuple[str, str]] = set()
    for shipment_id, event_type, details in existing_events:
        if (details or {}).get("synthetic") or (details or {}).get("synthetic_demo"):
            synthetic_event_types.add((shipment_id, event_type))

    action_keys = {
        _stable_id(tenant_id, "action-key", awb): awb
        for awb in awbs
        if _scenario_for(int(awb.removeprefix(SHIPMENT_PREFIX))).action_type
    }
    existing_action_keys = set(
        (
            await db.execute(
                select(TMSAction.idempotency_key).where(
                    TMSAction.idempotency_key.in_(list(action_keys))
                )
            )
        ).scalars().all()
    )
    existing_voice_conversations = set(
        (
            await db.execute(
                select(VoiceCall.conversation_id).where(
                    VoiceCall.conversation_id.in_(conversation_ids)
                )
            )
        ).scalars().all()
    )

    for index, awb in enumerate(awbs, start=1):
        shipment = shipment_map[awb]
        conversation = conversation_map[shipment.id]
        scenario = _scenario_for(index)
        language = LANGUAGES[(index - 1) % len(LANGUAGES)]
        senders = message_senders.setdefault(conversation.id, set())

        if "agent" not in senders:
            db.add(
                Message(
                    id=_stable_id(tenant_id, "agent-message", awb),
                    conversation_id=conversation.id,
                    sender="agent",
                    content=AGENT_MESSAGES[language],
                    created_at=conversation.created_at + timedelta(minutes=1),
                )
            )
            senders.add("agent")
            added["messages"] += 1
        if index % 4 != 0 and "customer" not in senders:
            db.add(
                Message(
                    id=_stable_id(tenant_id, "customer-message", awb),
                    conversation_id=conversation.id,
                    sender="customer",
                    content=CUSTOMER_MESSAGES[language],
                    created_at=conversation.created_at + timedelta(minutes=3),
                )
            )
            senders.add("customer")
            added["messages"] += 1

        agent_id, agent_name, hub = DELIVERY_AGENTS[(index - 1) % len(DELIVERY_AGENTS)]
        if (shipment.id, "DEMO_AGENT_ASSIGNED") not in synthetic_event_types:
            db.add(
                TimelineEvent(
                    id=_stable_id(tenant_id, "agent-event", awb),
                    shipment_id=shipment.id,
                    event_type="DEMO_AGENT_ASSIGNED",
                    description=f"Synthetic delivery agent assigned: {agent_name}",
                    details={
                        "synthetic_demo": True,
                        "delivery_agent_id": agent_id,
                        "delivery_agent_name": agent_name,
                        "delivery_hub": hub,
                    },
                    created_at=shipment.created_at + timedelta(minutes=1),
                )
            )
            synthetic_event_types.add((shipment.id, "DEMO_AGENT_ASSIGNED"))
            added["timeline_events"] += 1
        if (shipment.id, "NDR_INGESTED") not in synthetic_event_types:
            db.add(
                TimelineEvent(
                    id=_stable_id(tenant_id, "ndr-event", awb),
                    shipment_id=shipment.id,
                    event_type="NDR_INGESTED",
                    description=f"Synthetic NDR ingested ({shipment.ndr_reason})",
                    details={
                        "synthetic_demo": True,
                        "ndr_reason": shipment.ndr_reason,
                    },
                    created_at=shipment.created_at,
                )
            )
            synthetic_event_types.add((shipment.id, "NDR_INGESTED"))
            added["timeline_events"] += 1

        if scenario.action_type:
            idempotency_key = _stable_id(tenant_id, "action-key", awb)
            if idempotency_key not in existing_action_keys:
                db.add(
                    TMSAction(
                        id=_stable_id(tenant_id, "action", awb),
                        conversation_id=conversation.id,
                        shipment_id=shipment.id,
                        action_type=scenario.action_type,
                        idempotency_key=idempotency_key,
                        payload={
                            "synthetic_demo": True,
                            "action_type": scenario.action_type,
                        },
                        response={
                            "synthetic_demo": True,
                            "simulated": True,
                            "provider": "demo_seed",
                        },
                        status="completed",
                        retry_count=0,
                        created_at=conversation.created_at + timedelta(minutes=4),
                        updated_at=conversation.created_at + timedelta(minutes=4),
                    )
                )
                existing_action_keys.add(idempotency_key)
                added["tms_actions"] += 1

            if (shipment.id, "DEMO_RESCUE_ACTION") not in synthetic_event_types:
                db.add(
                    TimelineEvent(
                        id=_stable_id(tenant_id, "action-event", awb),
                        shipment_id=shipment.id,
                        event_type="DEMO_RESCUE_ACTION",
                        description=f"Synthetic rescue action completed: {scenario.action_type}",
                        details={
                            "synthetic_demo": True,
                            "action_type": scenario.action_type,
                            "simulated": True,
                        },
                        created_at=conversation.created_at + timedelta(minutes=4),
                    )
                )
                synthetic_event_types.add((shipment.id, "DEMO_RESCUE_ACTION"))
                added["timeline_events"] += 1

        if index % 50 == 0 and conversation.id not in existing_voice_conversations:
            db.add(
                VoiceCall(
                    id=_stable_id(tenant_id, "voice-call", awb),
                    conversation_id=conversation.id,
                    shipment_id=shipment.id,
                    call_number=1,
                    language=language,
                    provider="simulated",
                    simulated=True,
                    status="completed",
                    outcome="delivery_window_confirmed",
                    transcript_summary=(
                        "Synthetic demo call; no external provider was contacted."
                    ),
                    created_at=conversation.created_at + timedelta(minutes=5),
                )
            )
            existing_voice_conversations.add(conversation.id)
            added["voice_calls"] += 1

    return added


async def _tenant_totals(db, tenant_id: str) -> dict[str, int]:
    awbs = [f"{SHIPMENT_PREFIX}{index:04d}" for index in range(1, SHIPMENT_COUNT + 1)]
    shipment_scope = Shipment.tenant_id == tenant_id
    queries = {
        "shipments": select(func.count()).select_from(Shipment).where(shipment_scope),
        "demo_shipments": select(func.count())
        .select_from(Shipment)
        .where(shipment_scope, Shipment.awb.in_(awbs)),
        "customers": select(func.count())
        .select_from(Customer)
        .where(Customer.tenant_id == tenant_id),
        "brands": select(func.count()).select_from(Brand).where(Brand.tenant_id == tenant_id),
        "conversations": select(func.count())
        .select_from(Conversation)
        .join(Shipment, Shipment.id == Conversation.shipment_id)
        .where(shipment_scope),
        "messages": select(func.count())
        .select_from(Message)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .join(Shipment, Shipment.id == Conversation.shipment_id)
        .where(shipment_scope),
        "tms_actions": select(func.count())
        .select_from(TMSAction)
        .join(Shipment, Shipment.id == TMSAction.shipment_id)
        .where(shipment_scope),
        "timeline_events": select(func.count())
        .select_from(TimelineEvent)
        .join(Shipment, Shipment.id == TimelineEvent.shipment_id)
        .where(shipment_scope),
        "demo_delivery_agents": select(
            func.count(
                func.distinct(
                    TimelineEvent.details["delivery_agent_id"].as_string()
                )
            )
        )
        .select_from(TimelineEvent)
        .join(Shipment, Shipment.id == TimelineEvent.shipment_id)
        .where(shipment_scope, TimelineEvent.event_type == "DEMO_AGENT_ASSIGNED"),
        "voice_calls": select(func.count())
        .select_from(VoiceCall)
        .join(Shipment, Shipment.id == VoiceCall.shipment_id)
        .where(shipment_scope),
    }
    return {
        name: int((await db.scalar(query)) or 0)
        for name, query in queries.items()
    }


async def main() -> None:
    args = _arguments()
    tenant_id = _configured_tenant_id()
    raw_url = settings.database_url_unpooled if args.use_unpooled else settings.database_url
    if not raw_url:
        raise RuntimeError(
            "DATABASE_URL_UNPOOLED is required when --use-unpooled is selected."
        )

    url, connect_args = database_url_options(raw_url)
    _validate_target(
        url,
        use_unpooled=args.use_unpooled,
        expected_host=args.expected_host,
        expected_database=args.expected_database,
        expected_tenant_prefix=args.expected_tenant_prefix,
        tenant_id=tenant_id,
    )
    print(
        f"Target: {url.host}:{url.port or 5432}/{url.database}; "
        f"tenant prefix: {tenant_id[:12]}"
    )
    print(f"Mode: {'apply' if args.apply else 'dry-run'}")

    engine = create_async_engine(url, connect_args=connect_args, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as db:
        try:
            added = await _insert_missing_records(db, tenant_id)
            if args.apply:
                await db.commit()
                totals = await _tenant_totals(db, tenant_id)
            else:
                await db.rollback()
                totals = {}
        finally:
            if db.in_transaction():
                await db.rollback()
            await engine.dispose()

    print("Planned or inserted rows:")
    for entity, count in added.items():
        print(f"  {entity}: {count}")
    if args.apply:
        print("Verified tenant totals:")
        for entity, count in totals.items():
            print(f"  {entity}: {count}")
        if totals["demo_shipments"] != SHIPMENT_COUNT:
            raise RuntimeError(
                f"Expected {SHIPMENT_COUNT} synthetic shipments; "
                f"found {totals['demo_shipments']}."
            )
    else:
        print("No rows were written. Add --apply to persist this seed.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except SQLAlchemyError as exc:
        print(
            f"Demo seeding failed ({type(exc).__name__}); "
            "database details are redacted.",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
