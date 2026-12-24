"""Create idempotent synthetic demonstration records."""
import asyncio
import hashlib

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.credentials import tenant_fingerprint
from app.core.config import settings
from app.models.entities import Brand, Conversation, Customer, Message, Shipment, TimelineEvent


TENANT_KEY = settings.demo_tms_api_key or "DEMO-NDR-TENANT-KEY-CHANGE-ME-2026"
TENANT_ID = tenant_fingerprint(TENANT_KEY)
LANGUAGES = ["en", "hi", "hinglish", "ta"]
REASONS = [
    "CUSTOMER_NOT_REACHABLE",
    "ADDRESS_ISSUE",
    "FUTURE_DELIVERY_REQUESTED",
    "CUSTOMER_REFUSED",
    "COD_NOT_READY",
]
BRANDS = ["Northstar Retail", "FreshKart", "UrbanHome", "StyleBox", "BabyNest"]


async def main() -> None:
    async with AsyncSessionLocal() as db:
        brand_map = {}
        for name in BRANDS:
            brand = await db.scalar(
                select(Brand).where(Brand.tenant_id == TENANT_ID, Brand.name == name)
            )
            if brand is None:
                brand = Brand(
                    tenant_id=TENANT_ID,
                    name=name,
                    tone="professional",
                    allowed_actions=["reschedule", "update_address", "confirm_rto", "switch_prepaid"],
                    supported_languages=LANGUAGES,
                    reminder_interval_minutes=30,
                    messaging_preferences={"demo": True},
                )
                db.add(brand)
                await db.flush()
            brand_map[name] = brand

        customers = []
        for i in range(1, 21):
            email = f"customer{i:02d}@synthetic.local"
            customer = await db.scalar(
                select(Customer).where(
                    Customer.tenant_id == TENANT_ID,
                    Customer.email == email,
                )
            )
            if customer is None:
                customer = Customer(
                    tenant_id=TENANT_ID,
                    email=email,
                    password_hash=hashlib.sha256(f"DemoPass{i:02d}!".encode()).hexdigest(),
                    name=f"Synthetic Customer {i:02d}",
                    phone_masked=f"+91-98****{1000 + i}",
                )
                db.add(customer)
                await db.flush()
            customers.append(customer)

        for i in range(1, 101):
            awb = f"SYNTH-DEMO-{i:04d}"
            shipment = await db.scalar(
                select(Shipment).where(
                    Shipment.tenant_id == TENANT_ID,
                    Shipment.awb == awb,
                )
            )
            customer = customers[(i - 1) % len(customers)]
            language = LANGUAGES[(i - 1) % len(LANGUAGES)]
            reason = REASONS[(i - 1) % len(REASONS)]
            brand = brand_map[BRANDS[(i - 1) % len(BRANDS)]]
            if i <= 12:
                status = ["REATTEMPT_SCHEDULED", "ADDRESS_UPDATED", "RTO_CONFIRMED", "PREPAID_REQUESTED"][i % 4]
                conversation_status = "resolved"
            elif i <= 18:
                status = "NDR_PENDING"
                conversation_status = "escalated"
            elif i <= 24:
                status = "OPTED_OUT"
                conversation_status = "opted_out"
            else:
                status = "NDR_PENDING"
                conversation_status = "active"

            if shipment is None:
                shipment = Shipment(
                    tenant_id=TENANT_ID,
                    awb=awb,
                    brand_id=brand.id,
                    customer_id=customer.id,
                    ndr_reason=reason,
                    status=status,
                    preferred_language=language,
                    opted_out=conversation_status == "opted_out",
                )
                db.add(shipment)
                await db.flush()
                db.add(TimelineEvent(
                    shipment_id=shipment.id,
                    event_type="NDR_INGESTED",
                    description=f"Synthetic NDR ingested ({reason})",
                    details={"synthetic": True, "ndr_reason": reason},
                ))

            conversation = await db.scalar(
                select(Conversation).where(Conversation.shipment_id == shipment.id)
            )
            if conversation is None:
                conversation = Conversation(
                    shipment_id=shipment.id,
                    language=language,
                    status=conversation_status,
                    state={
                        "synthetic": True,
                        "pending_action": None,
                        "confirmation_received": False,
                    },
                    human_takeover=i % 35 == 0,
                    reminder_count=i % 4,
                    encrypted_tms_credential=None,
                )
                db.add(conversation)
                await db.flush()
                db.add(Message(
                    conversation_id=conversation.id,
                    sender="agent",
                    content={
                        "en": "Hello, we need to arrange your delivery.",
                        "hi": "नमस्ते, हमें आपकी डिलीवरी की व्यवस्था करनी है।",
                        "hinglish": "Namaste, aapki delivery arrange karni hai.",
                        "ta": "வணக்கம், உங்கள் டெலிவரியை ஏற்பாடு செய்ய வேண்டும்.",
                    }[language],
                ))
        await db.commit()

    print("Synthetic demo seed complete: 100 shipments, 20 customers, 5 brands.")
    print("Example customer: customer01@synthetic.local / DemoPass01!")


if __name__ == "__main__":
    asyncio.run(main())
