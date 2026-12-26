import asyncio
import logging
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError

from app.agents.graph import run_conversation_turn
from app.agents.llm import llm_service
from app.agents.safety import safety_engine
from app.core.config import settings
from app.core.credentials import (
    CredentialConfigurationError,
    decrypt_credential,
    encrypt_credential,
    tenant_fingerprint,
)
from app.core.database import AsyncSessionLocal
from app.integrations.tms_client import TMSClient, TMSContractError
from app.models.entities import (
    Brand,
    Conversation,
    Message,
    Reminder,
    Shipment,
    TimelineEvent,
    TMSAction,
)
from app.services.action_executor import ActionInProgress, action_executor

logger = logging.getLogger(__name__)
DEFAULT_ACTIONS = [
    "reschedule",
    "update_address",
    "confirm_rto",
    "switch_prepaid",
    "opt_out",
]
DEFAULT_LANGUAGES = ["en", "hi", "hinglish", "ta"]

# Track scheduler heartbeat for System Health endpoint
scheduler_health = {
    "last_run_at": None,
    "last_processed_count": 0,
    "last_error": None,
    "running": False,
}

# Track LLM availability observed in chat
llm_health = {
    "last_status": "configured" if settings.google_api_key else "unconfigured",
    "last_checked_at": None,
    "last_error": None,
}


class ConversationService:
    async def initialize(
        self,
        awb: str,
        tenant_key: str,
        *,
        tenant_id: str | None = None,
    ) -> tuple[str, list[str]]:
        tenant_key = tenant_key.strip()
        if not tenant_key:
            raise ValueError("A non-empty tenant credential is required")
        tenant_id = tenant_id or tenant_fingerprint(tenant_key)
        encrypted_key = encrypt_credential(tenant_key)

        client = TMSClient(api_key=tenant_key)
        try:
            shipment_data = await client.get_shipment(awb)
        finally:
            await client.close()

        async with AsyncSessionLocal() as db:
            shipment = (
                await db.execute(
                    select(Shipment).where(
                        Shipment.tenant_id == tenant_id,
                        Shipment.awb == awb,
                    )
                )
            ).scalar_one_or_none()

            if shipment is None:
                brand_name = shipment_data.get("brand")
                brand = (
                    await db.execute(
                        select(Brand).where(
                            Brand.tenant_id == tenant_id,
                            Brand.name == brand_name,
                        )
                    )
                ).scalar_one_or_none()
                if brand is None and brand_name:
                    brand = Brand(
                        tenant_id=tenant_id,
                        name=brand_name,
                        allowed_actions=DEFAULT_ACTIONS.copy(),
                        supported_languages=DEFAULT_LANGUAGES.copy(),
                        reminder_interval_minutes=settings.reminder_interval_minutes,
                        messaging_preferences={},
                    )
                    db.add(brand)
                    await db.flush()
                customer = shipment_data.get("customer") or {}
                shipment = Shipment(
                    tenant_id=tenant_id,
                    awb=awb,
                    brand_id=brand.id if brand else None,
                    ndr_reason=shipment_data.get(
                        "reason_code", "CUSTOMER_NOT_REACHABLE"
                    ),
                    status=shipment_data.get("status", "NDR_PENDING"),
                    preferred_language=customer.get("preferred_language"),
                    opted_out=bool(shipment_data.get("opted_out", False)),
                )
                db.add(shipment)
                await db.flush()
                db.add(
                    TimelineEvent(
                        shipment_id=shipment.id,
                        event_type="NDR_INGESTED",
                        description=f"NDR shipment ingested ({shipment.ndr_reason})",
                        details={"ndr_reason": shipment.ndr_reason},
                    )
                )
            else:
                brand = (
                    await db.get(Brand, shipment.brand_id)
                    if shipment.brand_id
                    else None
                )

            allowed_languages = (
                brand.supported_languages if brand else DEFAULT_LANGUAGES
            )
            reminder_interval = (
                brand.reminder_interval_minutes
                if brand and brand.reminder_interval_minutes
                else settings.reminder_interval_minutes
            )
            language = shipment.preferred_language or "en"
            if language not in allowed_languages:
                language = allowed_languages[0] if allowed_languages else "en"
            conversation = Conversation(
                shipment_id=shipment.id,
                language=language,
                status="active",
                state={},
                encrypted_tms_credential=encrypted_key,
                reminder_due_at=datetime.now(UTC)
                + timedelta(minutes=reminder_interval),
            )
            db.add(conversation)
            await db.flush()

            customer = shipment_data.get("customer") or {}
            address = shipment_data.get("address") or {}
            known_pii = {}
            if customer.get("name"):
                known_pii["NAME"] = customer["name"]
            if customer.get("phone"):
                known_pii["PHONE"] = customer["phone"]
            if address.get("line1"):
                known_pii["ADDRESS"] = address["line1"]

            state = self._base_state(conversation, shipment)
            state.update(
                {
                    "city": address.get("city", ""),
                    "allowed_actions": brand.allowed_actions
                    if brand
                    else DEFAULT_ACTIONS.copy(),
                    "supported_languages": allowed_languages,
                    "brand_tone": brand.tone if brand else "professional",
                    "known_pii": known_pii,
                }
            )
            state = await run_conversation_turn(state)
            opening = state["replies"][0]
            state["customer_message"] = ""
            conversation.state = state
            db.add(
                Message(
                    conversation_id=conversation.id,
                    sender="agent",
                    content=self._mask_for_storage(opening, known_pii),
                )
            )
            db.add(
                TimelineEvent(
                    shipment_id=shipment.id,
                    event_type="CONVERSATION_STARTED",
                    description="Customer recovery conversation initialized",
                    details={"conversation_id": conversation.id, "language": language},
                )
            )
            await db.commit()
            return conversation.id, [opening]

    def _base_state(self, conversation: Conversation, shipment: Shipment) -> dict:
        return {
            "conversation_id": conversation.id,
            "shipment_id": shipment.id,
            "awb": shipment.awb,
            "ndr_reason": shipment.ndr_reason,
            "language": conversation.language,
            "status": conversation.status,
            "customer_message": "",
            "collected_data": {},
            "confirmation_received": False,
            "opted_out": shipment.opted_out,
            "human_takeover": conversation.human_takeover,
            "reminder_count": conversation.reminder_count,
            "replies": [],
        }

    @staticmethod
    def _mask_for_storage(text: str, known_pii: dict[str, str] | None = None) -> str:
        return safety_engine.mask_pii(text, known_values=known_pii).masked_text

    @staticmethod
    def _language_not_supported(language: str) -> str:
        return {
            "en": "This brand cannot support that language. Please continue in a supported language or ask for an agent.",
            "hi": "यह ब्रांड इस भाषा में सहायता नहीं देता। कृपया समर्थित भाषा में लिखें या एजेंट से बात करें।",
            "hinglish": "Is brand mein yeh language supported nahi hai. Supported language mein likhein ya agent maangein.",
            "ta": "இந்த பிராண்டில் இந்த மொழி ஆதரிக்கப்படவில்லை. ஆதரிக்கப்படும் மொழியில் எழுதவும் அல்லது முகவரைக் கேட்கவும்.",
        }.get(
            language,
            "Please use a language supported by this brand or ask for an agent.",
        )

    @staticmethod
    def _unserviceable_pincode_reply(language: str, pincode: str) -> str:
        return {
            "hi": f"पिनकोड {pincode} पर हमारी डिलीवरी सेवा उपलब्ध नहीं है। कृपया दूसरा सही पिनकोड भेजें।",
            "hinglish": f"Pincode {pincode} par abhi delivery serviceable nahi hai. Please doosra valid pincode bhejein.",
            "ta": f"அஞ்சல் குறியீடு {pincode} சேவை பகுதியில் இல்லை. தயவுசெய்து வேறு சரியான பின்கோடை அனுப்புங்கள்.",
        }.get(
            language,
            f"Sorry, pincode {pincode} is currently not serviceable for delivery. Please share another serviceable 6-digit pincode.",
        )

    @staticmethod
    def _pincode_check_unavailable_reply(language: str) -> str:
        return {
            "hi": "अभी इस पिनकोड की सेवा उपलब्धता की पुष्टि नहीं हो सकी। कृपया थोड़ी देर बाद फिर कोशिश करें।",
            "hinglish": "Abhi pincode serviceability verify nahi ho paayi. Please thodi der baad phir try karein.",
            "ta": "இந்த அஞ்சல் குறியீட்டிற்கான சேவை கிடைப்பதை இப்போது சரிபார்க்க முடியவில்லை. சிறிது நேரம் கழித்து மீண்டும் முயற்சிக்கவும்.",
        }.get(
            language,
            "I couldn't verify delivery serviceability for that pincode right now. Please try again shortly.",
        )

    async def _try_check_pincode(
        self, pincode: str, encrypted_credential: str | None
    ) -> dict:
        if not encrypted_credential:
            raise TMSContractError("No TMS credential is available for pincode check")
        try:
            credential = decrypt_credential(encrypted_credential)
        except CredentialConfigurationError as exc:
            raise TMSContractError(
                "The stored TMS credential is unavailable for pincode check"
            ) from exc
        client = TMSClient(api_key=credential)
        try:
            return await client.check_pincode(pincode)
        except (httpx.HTTPError, TMSContractError) as exc:
            logger.warning("Pincode serviceability check failed")
            raise TMSContractError("Pincode serviceability could not be verified") from exc
        finally:
            await client.close()

    async def handle_message(self, conversation_id: str, text: str) -> list[str]:
        action_to_run: tuple[str, str, dict, str] | None = None
        async with AsyncSessionLocal() as db:
            conversation = await db.scalar(
                select(Conversation)
                .where(Conversation.id == conversation_id)
                .with_for_update()
            )
            if conversation is None:
                raise ValueError("Conversation not found")
            now = datetime.now(UTC)
            shipment = await db.get(Shipment, conversation.shipment_id)
            if shipment is None:
                raise ValueError("Shipment not found")

            # Refresh brand rules dynamically in case operator updated brand settings
            brand = (
                await db.get(Brand, shipment.brand_id) if shipment.brand_id else None
            )
            known_pii = (conversation.state or {}).get("known_pii") or {}
            safety = safety_engine.mask_pii(text, known_values=known_pii)

            if safety.opted_out:
                shipment.opted_out = True
                conversation.status = "opted_out"
                conversation.reminder_due_at = None
                conversation.processing_started_at = None
                conversation.state = {
                    **(conversation.state or {}),
                    "opted_out": True,
                    "pending_action": "opt_out",
                    "pending_payload": {"reason": "Customer requested STOP"},
                    "confirmation_received": False,
                }
                db.add(
                    Message(
                        conversation_id=conversation_id,
                        sender="customer",
                        content=safety.masked_text,
                    )
                )
                opt_out_reply = self._opt_out_success(conversation.language)
                db.add(
                    Message(
                        conversation_id=conversation_id,
                        sender="agent",
                        content=self._mask_for_storage(opt_out_reply, known_pii),
                    )
                )
                db.add(
                    TimelineEvent(
                        shipment_id=shipment.id,
                        event_type="CUSTOMER_OPTED_OUT",
                        description="Customer opted out via STOP command; reminders cancelled",
                        details={"conversation_id": conversation_id},
                    )
                )
                await db.execute(
                    update(Reminder)
                    .where(
                        Reminder.conversation_id == conversation_id,
                        Reminder.status == "queued",
                    )
                    .values(status="cancelled")
                )
                encrypted_credential = conversation.encrypted_tms_credential
                await db.commit()
                try:
                    credential = decrypt_credential(encrypted_credential or "")
                except CredentialConfigurationError as exc:
                    logger.error(
                        "STOP was stored locally; TMS credential is unavailable (%s)",
                        type(exc).__name__,
                    )
                    return [opt_out_reply]
                try:
                    await action_executor.execute(
                        conversation_id,
                        "opt_out",
                        {"reason": "Customer requested STOP"},
                        api_key=credential,
                    )
                except (
                    httpx.HTTPError,
                    ValueError,
                    ActionInProgress,
                    RuntimeError,
                ) as exc:
                    logger.warning(
                        "STOP was stored locally; TMS sync did not complete (%s)",
                        type(exc).__name__,
                    )
                return [opt_out_reply]

            if conversation.processing_started_at:
                age = now - conversation.processing_started_at
                lease = timedelta(
                    seconds=settings.tms_timeout_seconds
                    * (settings.tms_max_retries + 1)
                    + 30
                )
                if age <= lease:
                    return [self._busy_text(conversation.language)]
                conversation.processing_started_at = None

            if conversation.human_takeover:
                db.add(
                    Message(
                        conversation_id=conversation_id,
                        sender="customer",
                        content=safety.masked_text,
                    )
                )
                db.add(
                    TimelineEvent(
                        shipment_id=shipment.id,
                        event_type="CUSTOMER_MESSAGE",
                        description="Customer message received while human agent holds conversation",
                        details={"conversation_id": conversation_id},
                    )
                )
                await db.commit()
                return ["This conversation is with a human agent."]

            if shipment.opted_out:
                db.add(
                    Message(
                        conversation_id=conversation_id,
                        sender="customer",
                        content=safety.masked_text,
                    )
                )
                conversation.reminder_due_at = None
                await db.commit()
                return []

            state = {
                **self._base_state(conversation, shipment),
                **(conversation.state or {}),
            }
            if brand:
                state["allowed_actions"] = brand.allowed_actions
                state["supported_languages"] = brand.supported_languages
                state["brand_tone"] = brand.tone

            previous_language = conversation.language
            state["customer_message"] = text
            state["replies"] = []
            state = await run_conversation_turn(state)

            # Optional LLM-assisted intent extraction when deterministic result is unknown
            if (
                state.get("intent") == "unknown"
                and settings.enable_live_llm_in_chat
                and llm_service.has_any_configured_provider()
            ):
                try:
                    outcome = await llm_service.extract_intent_with_metadata(
                        masked_message=state.get("masked_message", safety.masked_text),
                        safe_context={
                            "ndr_reason": state.get("ndr_reason"),
                            "language": state.get("language"),
                            "pending_action": state.get("pending_action"),
                        },
                    )
                    llm_result = outcome.result
                    llm_health["last_status"] = "healthy"
                    llm_health["last_checked_at"] = now.isoformat()
                    llm_health["last_error"] = None
                    state["used_llm"] = True
                    state["llm_provider"] = outcome.provider
                    state["llm_fallback_used"] = outcome.fallback_used
                    state["llm_latency_ms"] = outcome.latency_ms
                    if llm_result.language.value in state.get(
                        "supported_languages", DEFAULT_LANGUAGES
                    ):
                        state["language"] = llm_result.language.value
                    # Only apply safe non-authorizing intents from LLM; confirmations stay deterministic
                    if llm_result.intent.value in {
                        "human_support",
                        "refund_request",
                        "discount_request",
                        "off_topic",
                        "abuse",
                    }:
                        state["intent"] = llm_result.intent.value
                except (httpx.HTTPError, RuntimeError, ValueError, OSError) as exc:
                    llm_health["last_status"] = "degraded"
                    llm_health["last_checked_at"] = now.isoformat()
                    llm_health["last_error"] = type(exc).__name__
                    state["llm_fallback"] = True
                    state["llm_provider"] = "deterministic"
                    logger.warning(
                        "All LLM providers unavailable; using deterministic fallback (%s)",
                        type(exc).__name__,
                    )

            supported_languages = state.get("supported_languages", DEFAULT_LANGUAGES)
            if state["language"] not in supported_languages:
                response_language = state["language"]
                state["language"] = previous_language
                state["pending_action"] = None
                state["pending_payload"] = {}
                state["confirmation_received"] = False
                state["replies"] = [self._language_not_supported(response_language)]

            allowed_actions = state.get("allowed_actions", DEFAULT_ACTIONS)
            action = state.get("pending_action")
            if action and action != "opt_out" and action not in allowed_actions:
                response_language = state["language"]
                state["intent"] = "action_not_allowed"
                state["pending_action"] = None
                state["pending_payload"] = {}
                state["confirmation_received"] = False
                state["replies"] = [self._action_not_allowed(response_language)]
                db.add(
                    TimelineEvent(
                        shipment_id=shipment.id,
                        event_type="VALIDATION_FAILED",
                        description=f"Action {action} blocked by brand configuration",
                        details={"action_type": action},
                    )
                )

            # Check pincode serviceability through TMS before confirming address updates
            if (
                state.get("pending_action") == "update_address"
                and (state.get("pending_payload") or {}).get("pincode")
                and not state.get("confirmation_received")
                and state.get("intent") == "update_address"
            ):
                pincode = str(state["pending_payload"]["pincode"])
                try:
                    serviceability = await self._try_check_pincode(
                        pincode, conversation.encrypted_tms_credential
                    )
                except TMSContractError:
                    state["confirmation_received"] = False
                    state["intent"] = "provide_information"
                    state["pending_action"] = None
                    state["pending_payload"] = {}
                    state["missing_fields"] = ["pincode"]
                    state["replies"] = [
                        self._pincode_check_unavailable_reply(state["language"])
                    ]
                    db.add(
                        TimelineEvent(
                            shipment_id=shipment.id,
                            event_type="VALIDATION_FAILED",
                            description="Address update blocked: pincode serviceability could not be verified",
                            details={"serviceability_check": "unavailable"},
                        )
                    )
                    serviceability = None
                if serviceability and serviceability["serviceable"] is False:
                    state["confirmation_received"] = False
                    state["intent"] = "provide_information"
                    state["missing_fields"] = ["pincode"]
                    state["pending_payload"] = {
                        k: v
                        for k, v in (state.get("pending_payload") or {}).items()
                        if k != "pincode"
                    }
                    state["replies"] = [
                        self._unserviceable_pincode_reply(state["language"], pincode)
                    ]
                    db.add(
                        TimelineEvent(
                            shipment_id=shipment.id,
                            event_type="VALIDATION_FAILED",
                            description="Address update blocked: pincode not serviceable",
                            details={"serviceable": False, "simulated": bool(serviceability.get("simulated"))},
                        )
                    )

            customer_masked = safety.masked_text
            state["customer_message"] = state.get("masked_message", customer_masked)
            conversation.language = state["language"]
            conversation.state = state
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
                Message(
                    conversation_id=conversation_id,
                    sender="customer",
                    content=customer_masked,
                )
            )
            db.add(
                TimelineEvent(
                    shipment_id=shipment.id,
                    event_type="CUSTOMER_MESSAGE",
                    description=f"Customer replied ({state.get('intent', 'unknown')})",
                    details={
                        "conversation_id": conversation_id,
                        "language": state["language"],
                        "intent": state.get("intent", "unknown"),
                    },
                )
            )
            replies = list(state.get("replies", []))

            if state.get("pending_action") == "opt_out" and state.get("opted_out"):
                credential = decrypt_credential(
                    conversation.encrypted_tms_credential or ""
                )
                action_to_run = (
                    conversation_id,
                    "opt_out",
                    state["pending_payload"],
                    credential,
                )
                conversation.status = "active"
            elif state.get("confirmation_received") and state.get("pending_action"):
                credential = decrypt_credential(
                    conversation.encrypted_tms_credential or ""
                )
                db.add(
                    TimelineEvent(
                        shipment_id=shipment.id,
                        event_type="CUSTOMER_CONFIRMED",
                        description=f"Customer confirmed {state['pending_action']}",
                        details={"action_type": state["pending_action"]},
                    )
                )
                db.add(
                    TimelineEvent(
                        shipment_id=shipment.id,
                        event_type="TMS_ACTION_PREPARED",
                        description=f"Prepared idempotent TMS action: {state['pending_action']}",
                        details={"action_type": state["pending_action"]},
                    )
                )
                action_to_run = (
                    conversation_id,
                    state["pending_action"],
                    state["pending_payload"],
                    credential,
                )
            else:
                for reply in replies:
                    db.add(
                        Message(
                            conversation_id=conversation_id,
                            sender="agent",
                            content=self._mask_for_storage(reply, known_pii),
                        )
                    )
                await db.commit()
                return replies
            conversation.processing_started_at = now
            await db.commit()

        if action_to_run is None:
            return replies

        conversation_id, action, payload, credential = action_to_run
        try:
            result = await action_executor.execute(
                conversation_id,
                action,
                payload,
                api_key=credential,
            )
        except (httpx.HTTPError, ValueError, ActionInProgress, RuntimeError) as exc:
            logger.warning("TMS action did not complete (%s)", type(exc).__name__)
            failure = self._failure_reply(
                state["language"],
                type(exc).__name__,
            )
            async with AsyncSessionLocal() as db:
                conversation = await db.get(Conversation, conversation_id)
                if conversation is not None:
                    conversation.status = "active"
                    conversation.reminder_due_at = None
                    conversation.processing_started_at = None
                    conversation.state = {
                        **(conversation.state or {}),
                        "confirmation_received": False,
                    }
                    db.add(
                        Message(
                            conversation_id=conversation_id,
                            sender="agent",
                            content=self._mask_for_storage(failure, known_pii),
                        )
                    )
                    db.add(
                        TimelineEvent(
                            shipment_id=conversation.shipment_id,
                            event_type="TMS_ACTION_UNCERTAIN",
                            description=f"TMS write did not confirm ({action}); flagged for reconciliation",
                            details={
                                "action_type": action,
                                "error_type": type(exc).__name__,
                            },
                        )
                    )
                    await db.commit()
            return [failure]

        async with AsyncSessionLocal() as db:
            conversation = await db.get(Conversation, conversation_id)
            if conversation is None:
                raise ValueError("Conversation not found after TMS completion")
            shipment = await db.get(Shipment, conversation.shipment_id)
            opted_out = action == "opt_out" or bool(shipment and shipment.opted_out)
            conversation.status = "opted_out" if opted_out else "resolved"
            conversation.resolved_at = datetime.now(UTC)
            conversation.reminder_due_at = None
            conversation.processing_started_at = None
            payment_link = result.get("payment_link") if isinstance(result, dict) else None
            conversation.state = {
                **(conversation.state or {}),
                "action_result": result,
                "payment_link": payment_link,
                "confirmation_received": False,
                "pending_action": None,
                "pending_payload": {},
            }
            reply = (
                self._opt_out_success(state["language"])
                if opted_out
                else self._success_reply(state["language"], action, payment_link)
            )
            db.add(
                Message(
                    conversation_id=conversation_id,
                    sender="agent",
                    content=self._mask_for_storage(reply, known_pii),
                )
            )
            db.add(
                TimelineEvent(
                    shipment_id=conversation.shipment_id,
                    event_type="CONVERSATION_RESOLVED",
                    description=(
                        "Conversation closed after opt-out"
                        if opted_out
                        else f"Conversation resolved via {action}"
                    ),
                    details={"action_type": action, "status": conversation.status},
                )
            )
            await db.execute(
                update(Reminder)
                .where(
                    Reminder.conversation_id == conversation_id,
                    Reminder.status == "queued",
                )
                .values(status="cancelled")
            )
            await db.commit()
        return [reply]

    def _busy_text(self, language: str) -> str:
        return {
            "hi": "आपका अनुरोध अभी संसाधित हो रहा है। कृपया थोड़ी देर बाद फिर प्रयास करें।",
            "hinglish": "Aapka request process ho raha hai. Thodi der baad phir try karein.",
            "ta": "உங்கள் கோரிக்கை செயலாக்கப்படுகிறது. சிறிது நேரம் கழித்து முயற்சிக்கவும்.",
        }.get(
            language, "Your request is still being processed. Please try again shortly."
        )

    def _action_not_allowed(self, language: str) -> str:
        return {
            "hi": "यह विकल्प इस ब्रांड के लिए उपलब्ध नहीं है। कृपया एजेंट से बात करें।",
            "hinglish": "Yeh action is brand ke liye available nahi hai. Agent se baat karein.",
            "ta": "இந்த பிராண்டிற்கு இந்த செயல் அனுமதிக்கப்படவில்லை. முகவருடன் பேசுங்கள்.",
        }.get(
            language,
            "That action is not available for this brand. Please contact an agent.",
        )

    def _opt_out_success(self, language: str) -> str:
        return {
            "hi": "आपको ऑप्ट आउट कर दिया गया है। आगे संदेश नहीं भेजा जाएगा।",
            "hinglish": "Aapko opt out kar diya gaya hai. Aage message nahi bhejenge.",
            "ta": "நீங்கள் விலகியுள்ளீர்கள். மேலும் செய்திகள் அனுப்பப்படாது.",
        }.get(language, "You have been opted out. We will not send further messages.")

    def _success_reply(
        self, language: str, action: str, payment_link: dict | None = None
    ) -> str:
        action_names = {
            "reschedule": (
                "re-attempt has been scheduled",
                "पुनः डिलीवरी शेड्यूल हो गई है।",
                "மீண்டும் டெலிவரி திட்டமிடப்பட்டது.",
            ),
            "update_address": (
                "address update has been confirmed",
                "पता अपडेट हो गया है।",
                "முகவரி புதுப்பிக்கப்பட்டது.",
            ),
            "confirm_rto": (
                "RTO has been confirmed",
                "RTO पुष्टि हो गया है।",
                "RTO உறுதிப்படுத்தப்பட்டது.",
            ),
            "switch_prepaid": (
                "prepaid payment link was generated",
                "प्रीपेड भुगतान लिंक तैयार किया गया है।",
                "ப்ரீபெய்ட் கட்டண இணைப்பு உருவாக்கப்பட்டது.",
            ),
        }
        if language == "hi":
            base = action_names[action][1]
        elif language == "ta":
            base = action_names[action][2]
        else:
            base = f"The {action_names[action][0]}."
        if action == "switch_prepaid" and payment_link and payment_link.get("url"):
            suffix = " (Simulated)" if payment_link.get("simulated") else ""
            return f"{base} {payment_link['url']}{suffix}"
        return base

    def _failure_reply(self, language: str, error: str) -> str:
        return {
            "hi": "यह बदलाव अभी TMS में पुष्टि नहीं हुआ। ऑपरेशन टीम इसे सुरक्षित रूप से जांचेगी।",
            "ta": "TMSல் மாற்றம் உறுதியாகவில்லை. ஆபரேஷன்ஸ் குழு சரிபார்க்கும்.",
        }.get(
            language,
            "The TMS could not confirm this update. Operations will review it safely.",
        )

    async def process_due_reminders(self, now: datetime | None = None) -> int:
        now = now or datetime.now(UTC)
        processed = 0
        async with AsyncSessionLocal() as db:
            due = (
                (
                    await db.execute(
                        select(Conversation)
                        .where(
                            Conversation.reminder_due_at <= now,
                            Conversation.status == "active",
                            Conversation.human_takeover.is_(False),
                        )
                        .order_by(Conversation.reminder_due_at)
                        .limit(100)
                        .with_for_update(skip_locked=True)
                    )
                )
                .scalars()
                .all()
            )
            for conversation in due:
                shipment = await db.get(Shipment, conversation.shipment_id)
                if shipment is None or shipment.opted_out:
                    conversation.reminder_due_at = None
                    if shipment and shipment.opted_out:
                        conversation.status = "opted_out"
                    await db.execute(
                        update(Reminder)
                        .where(
                            Reminder.conversation_id == conversation.id,
                            Reminder.status == "queued",
                        )
                        .values(status="cancelled")
                    )
                    processed += 1
                    continue
                if conversation.reminder_count == 0:
                    brand = (
                        await db.get(Brand, shipment.brand_id)
                        if shipment.brand_id
                        else None
                    )
                    interval = (
                        brand.reminder_interval_minutes
                        if brand and brand.reminder_interval_minutes
                        else settings.reminder_interval_minutes
                    )
                    conversation.reminder_count = 1
                    conversation.reminder_due_at = now + timedelta(minutes=interval)
                    reminder = Reminder(
                        conversation_id=conversation.id,
                        reminder_number=1,
                        status="queued",
                    )
                    db.add(reminder)
                    reminder_text = self._reminder_text(conversation.language)
                    db.add(
                        Message(
                            conversation_id=conversation.id,
                            sender="agent",
                            content=self._mask_for_storage(reminder_text),
                        )
                    )
                    db.add(
                        TimelineEvent(
                            shipment_id=shipment.id,
                            event_type="REMINDER_QUEUED",
                            description="One reminder queued for delivery",
                            details={"reminder_number": 1},
                        )
                    )
                else:
                    conversation.status = "escalated"
                    conversation.human_takeover = True
                    conversation.reminder_due_at = None
                    await db.execute(
                        update(Reminder)
                        .where(
                            Reminder.conversation_id == conversation.id,
                            Reminder.status == "queued",
                        )
                        .values(status="cancelled")
                    )
                    db.add(
                        TimelineEvent(
                            shipment_id=shipment.id,
                            event_type="CONVERSATION_ESCALATED",
                            description="Unresolved conversation escalated after its reminder",
                            details={"conversation_id": conversation.id},
                        )
                    )
                processed += 1
            await db.commit()
        scheduler_health["last_run_at"] = now.isoformat()
        scheduler_health["last_processed_count"] = processed
        scheduler_health["last_error"] = None
        return processed

    def _reminder_text(self, language: str) -> str:
        return {
            "hi": "डिलीवरी में मदद चाहिए? कृपया अपना पसंदीदा विकल्प बताएं।",
            "hinglish": "Delivery mein help chahiye? Apna preferred option batayein.",
            "ta": "டெலிவரிக்கு உதவி வேண்டுமா? உங்கள் விருப்பத்தை தெரிவிக்கவும்.",
        }.get(language, "Would you still like help resolving your delivery?")


conversation_service = ConversationService()


async def recover_stale_work() -> None:
    cutoff = datetime.now(UTC) - timedelta(
        seconds=settings.tms_timeout_seconds * (settings.tms_max_retries + 1) + 30
    )
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(TMSAction)
            .where(
                TMSAction.status == "executing",
                TMSAction.updated_at < cutoff,
            )
            .values(status="uncertain", updated_at=datetime.now(UTC))
        )
        await db.execute(
            update(Conversation)
            .where(Conversation.processing_started_at < cutoff)
            .values(processing_started_at=None)
        )
        await db.commit()


async def reminder_scheduler() -> None:
    scheduler_health["running"] = True
    try:
        while True:
            try:
                await conversation_service.process_due_reminders()
            except SQLAlchemyError as exc:
                scheduler_health["last_error"] = type(exc).__name__
                logger.error("Reminder scheduling pass failed (%s)", type(exc).__name__)
            await asyncio.sleep(max(1, settings.reminder_poll_seconds))
    finally:
        scheduler_health["running"] = False
