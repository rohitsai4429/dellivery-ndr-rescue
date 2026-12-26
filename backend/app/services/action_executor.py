import hashlib
import json
import logging
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.agents.validators import business_validator
from app.core.config import settings
from app.core.credentials import decrypt_credential
from app.core.database import AsyncSessionLocal
from app.core.tenant_credentials import tms_credential_belongs_to_tenant
from app.integrations.tms_client import TMSClient
from app.models.entities import (
    Brand,
    Conversation,
    Shipment,
    TimelineEvent,
    TMSAction,
)

logger = logging.getLogger(__name__)


class ActionInProgress(RuntimeError):
    pass


class ActionNotFound(ValueError):
    pass


class ActionConflict(ValueError):
    pass


class ActionExecutor:
    @staticmethod
    def generate_key(shipment_id: str, action_type: str, payload: dict) -> str:
        canonical = json.dumps(
            {
                "shipment_id": shipment_id,
                "action_type": action_type,
                "payload": payload,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @staticmethod
    def _action_is_reflected(shipment: dict, action_type: str, payload: dict) -> bool:
        status = shipment.get("status")
        if action_type == "reschedule":
            return (
                status == "REATTEMPT_SCHEDULED"
                and str(shipment.get("delivery_date")) == payload.get("delivery_date")
                and shipment.get("delivery_slot") == payload.get("slot")
            )
        if action_type == "update_address":
            address = shipment.get("address") or {}
            return status == "ADDRESS_UPDATED" and all(
                address.get(key) == value for key, value in payload.items()
            )
        if action_type == "confirm_rto":
            return status == "RTO_CONFIRMED"
        if action_type == "switch_prepaid":
            return status == "PREPAID_REQUESTED"
        if action_type == "opt_out":
            return shipment.get("opted_out") is True
        return False

    async def reconcile_uncertain(self, action_id: str, tenant_id: str) -> dict:
        async with AsyncSessionLocal() as db:
            action = await db.scalar(
                select(TMSAction)
                .join(Shipment, Shipment.id == TMSAction.shipment_id)
                .where(
                    TMSAction.id == action_id,
                    Shipment.tenant_id == tenant_id,
                )
                .with_for_update()
            )
            if action is None:
                raise ActionNotFound("TMS action not found")
            if action.status != "uncertain":
                return {"status": action.status, "reconciled": False}
            conversation = await db.get(Conversation, action.conversation_id)
            shipment = await db.get(Shipment, action.shipment_id)
            if conversation is None or shipment is None:
                raise ActionConflict("Action references missing records")
            credential = decrypt_credential(conversation.encrypted_tms_credential or "")
            if not await tms_credential_belongs_to_tenant(
                db, shipment.tenant_id, credential
            ):
                raise ActionConflict("Tenant credential mismatch")
            awb = shipment.awb
            action_type = action.action_type
            payload = action.payload

        client = TMSClient(api_key=credential)
        try:
            remote_shipment = await client.get_shipment(awb)
        finally:
            await client.close()

        if not self._action_is_reflected(remote_shipment, action_type, payload):
            return {"status": "uncertain", "reconciled": False}

        response = {
            "success": True,
            "awb": awb,
            "action": action_type,
            "status": remote_shipment.get("status"),
            "reconciled": True,
        }
        async with AsyncSessionLocal() as db:
            action = await db.scalar(
                select(TMSAction)
                .join(Shipment, Shipment.id == TMSAction.shipment_id)
                .where(
                    TMSAction.id == action_id,
                    Shipment.tenant_id == tenant_id,
                )
                .with_for_update()
            )
            if action is None:
                raise ActionNotFound("TMS action not found")
            if action.status != "uncertain":
                return {"status": action.status, "reconciled": False}
            action.status = "completed"
            action.response = response
            action.updated_at = datetime.now(UTC)
            shipment = await db.get(Shipment, action.shipment_id)
            if shipment is None:
                raise ActionConflict("Shipment missing while recording reconciliation")
            shipment.status = response.get("status", shipment.status)
            if action_type == "opt_out":
                shipment.opted_out = True
            db.add(
                TimelineEvent(
                    shipment_id=shipment.id,
                    event_type="TMS_ACTION_RECONCILED",
                    description=f"{action_type} confirmed from TMS shipment state",
                    details={"action_type": action_type},
                )
            )
            await db.commit()
        return {"status": "completed", "reconciled": True, "response": response}

    async def execute(
        self,
        conversation_id: str,
        action_type: str,
        payload: dict,
        api_key: str,
    ) -> dict:
        async with AsyncSessionLocal() as db:
            conversation = await db.scalar(
                select(Conversation)
                .where(Conversation.id == conversation_id)
                .with_for_update()
            )
            if conversation is None:
                raise ValueError("Conversation not found")
            shipment = await db.get(Shipment, conversation.shipment_id)
            if shipment is None:
                raise ValueError("Shipment not found")
            if not await tms_credential_belongs_to_tenant(
                db, shipment.tenant_id, api_key
            ):
                raise ValueError("Tenant credential mismatch")

            key = self.generate_key(shipment.id, action_type, payload)
            existing = (
                await db.execute(
                    select(TMSAction).where(TMSAction.idempotency_key == key)
                )
            ).scalar_one_or_none()
            if existing and existing.status == "completed":
                return existing.response or {}
            if existing and existing.status == "permanently_failed":
                raise ValueError("Action permanently failed")
            if existing and existing.status == "executing":
                started = existing.updated_at or existing.created_at
                stale_after = timedelta(
                    seconds=settings.tms_timeout_seconds
                    * (settings.tms_max_retries + 1)
                    + 30
                )
                if datetime.now(UTC) - started <= stale_after:
                    raise ActionInProgress("Action is currently executing")
                existing.status = "uncertain"
                existing.updated_at = datetime.now(UTC)
                await db.commit()
                raise ActionInProgress("Action requires TMS reconciliation")
            if existing and existing.status == "uncertain":
                raise ActionInProgress("Action requires TMS reconciliation")

            if conversation.human_takeover:
                raise ValueError("Human takeover is active")
            if shipment.opted_out and action_type != "opt_out":
                raise ValueError("Customer opted out")
            if action_type != "opt_out":
                state = conversation.state or {}
                if (
                    state.get("pending_action") != action_type
                    or state.get("pending_payload") != payload
                    or state.get("confirmation_received") is not True
                ):
                    raise ValueError("Action confirmation is stale or missing")
                if shipment.status not in {"NDR_PENDING", "pending"}:
                    raise ValueError("Shipment is no longer eligible for an NDR action")

            brand = (
                await db.get(Brand, shipment.brand_id) if shipment.brand_id else None
            )
            allowed = (
                brand.allowed_actions
                if brand
                else [
                    "reschedule",
                    "update_address",
                    "confirm_rto",
                    "switch_prepaid",
                    "opt_out",
                ]
            )
            if action_type != "opt_out" and action_type not in allowed:
                raise ValueError("Action is not permitted for this brand")

            validation = business_validator.validate(action_type, payload)
            if not validation.valid:
                raise ValueError("Action payload failed business validation")

            if existing is None:
                insert_stmt = (
                    insert(TMSAction)
                    .values(
                        conversation_id=conversation_id,
                        shipment_id=shipment.id,
                        action_type=action_type,
                        idempotency_key=key,
                        payload=payload,
                        status="pending",
                        retry_count=0,
                    )
                    .on_conflict_do_nothing()
                )
                await db.execute(insert_stmt)
                await db.commit()
                existing = (
                    await db.execute(
                        select(TMSAction).where(TMSAction.idempotency_key == key)
                    )
                ).scalar_one_or_none()
                if existing is None:
                    raise ActionInProgress(
                        "Another action for this shipment is pending reconciliation"
                    )
            elif existing.payload != payload or existing.action_type != action_type:
                raise ValueError("Idempotency key conflicts with a changed payload")

            claim = await db.execute(
                update(TMSAction)
                .where(
                    TMSAction.id == existing.id,
                    TMSAction.status == "pending",
                )
                .values(
                    status="executing",
                    retry_count=TMSAction.retry_count + 1,
                    updated_at=datetime.now(UTC),
                )
            )
            await db.commit()
            if claim.rowcount != 1:
                raise ActionInProgress("Action is currently executing")

            awb = shipment.awb
            action_id = existing.id

        client = TMSClient(api_key=api_key)
        try:
            response = await client.execute_action(
                awb=awb,
                action=action_type,
                payload=payload,
                idempotency_key=key,
            )
            if not isinstance(response, dict) or response.get("success") is not True:
                raise RuntimeError("TMS did not confirm the requested action")
            try:
                provider_shipment = await client.get_shipment(awb)
                response["provider_status"] = provider_shipment["status"]
                response["provider_status_refreshed"] = True
            except (httpx.HTTPError, RuntimeError) as exc:
                logger.warning(
                    "TMS accepted action but shipment status refresh failed (%s)",
                    type(exc).__name__,
                )
                response["provider_status_refreshed"] = False
        except (httpx.TransportError, httpx.HTTPStatusError, RuntimeError) as exc:
            status = "uncertain"
            if isinstance(exc, httpx.HTTPStatusError):
                code = exc.response.status_code
                if 400 <= code < 500 and code not in {408, 429}:
                    status = "permanently_failed"
            async with AsyncSessionLocal() as db:
                await db.execute(
                    update(TMSAction)
                    .where(TMSAction.id == action_id, TMSAction.status == "executing")
                    .values(status=status, updated_at=datetime.now(UTC))
                )
                await db.commit()
            raise
        finally:
            await client.close()

        async with AsyncSessionLocal() as db:
            action_result = await db.execute(
                select(TMSAction).where(TMSAction.id == action_id).with_for_update()
            )
            action = action_result.scalar_one()
            if action.status == "completed":
                return action.response or response
            action.status = "completed"
            action.response = response
            action.updated_at = datetime.now(UTC)

            shipment = await db.get(Shipment, action.shipment_id)
            if shipment is None:
                raise ValueError("Shipment not found while recording TMS result")
            shipment.status = response.get("provider_status", shipment.status)
            if action_type == "opt_out":
                shipment.opted_out = True
            db.add(
                TimelineEvent(
                    shipment_id=shipment.id,
                    event_type="TMS_ACTION_COMPLETED",
                    description=f"{action_type} completed",
                    details={
                        "action_type": action_type,
                        "idempotency_key": key,
                        "provider_status_refreshed": response.get(
                            "provider_status_refreshed", False
                        ),
                    },
                )
            )
            await db.commit()
            return response


action_executor = ActionExecutor()
