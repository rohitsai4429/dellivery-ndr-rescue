import hashlib
import json

import httpx
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.entities import (
    Conversation,
    Shipment,
    TMSAction,
    TimelineEvent,
)
from app.integrations.tms_client import TMSClient


class ActionExecutor:

    @staticmethod
    def generate_key(
        conversation_id,
        action_type,
        payload,
    ):
        data = json.dumps(
            {
                "conversation_id": conversation_id,
                "action_type": action_type,
                "payload": payload,
            },
            sort_keys=True,
        )

        return hashlib.sha256(data.encode()).hexdigest()

    async def execute(
        self,
        conversation_id: str,
        action_type: str,
        payload: dict,
        api_key: str | None = None,
    ):
        key = self.generate_key(
            conversation_id,
            action_type,
            payload,
        )

        async with AsyncSessionLocal() as db:

            conversation = await db.get(
                Conversation,
                conversation_id,
                with_for_update=True,
            )

            if conversation is None:
                raise ValueError("Conversation not found")

            if conversation.human_takeover:
                raise ValueError("Human takeover is active")

            shipment = await db.get(
                Shipment,
                conversation.shipment_id,
            )

            if shipment is None:
                raise ValueError("Shipment not found")

            if shipment.opted_out and action_type != "opt_out":
                raise ValueError("Customer opted out")

            result = await db.execute(
                select(TMSAction).where(
                    TMSAction.idempotency_key == key
                )
            )

            action = result.scalar_one_or_none()

            if action and action.status == "completed":
                return action.response

            if action is None:
                action = TMSAction(
                    conversation_id=conversation_id,
                    action_type=action_type,
                    idempotency_key=key,
                    payload=payload,
                    status="pending",
                )

                db.add(action)

            await db.commit()

            client = TMSClient(api_key=api_key)

            try:
                response = await client.execute_action(
                    awb=shipment.awb,
                    action=action_type,
                    payload=payload,
                    idempotency_key=key,
                )

                # Serialize completion for concurrent retries.
                result = await db.execute(
                    select(TMSAction)
                    .where(TMSAction.idempotency_key == key)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )

                action = result.scalar_one()

                if action.status == "completed":
                    return action.response

                action.status = "completed"
                action.response = response

                shipment.status = response.get(
                    "status",
                    shipment.status,
                )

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
                        },
                    )
                )

                await db.commit()

                return response

            except (httpx.TransportError, httpx.HTTPStatusError):
                await db.rollback()

                # Keep pending state for safe reconciliation.
                # Never assume a timed-out write failed.
                raise

            finally:
                await client.close()


action_executor = ActionExecutor()