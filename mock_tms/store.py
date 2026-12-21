import json
import hashlib

from copy import deepcopy
from pathlib import Path
from threading import RLock
from datetime import datetime, timezone


DATASET_PATH = (
    Path(__file__).resolve().parents[1]
    / "datasets"
    / "ndr_events.jsonl"
)


class TMSStore:
    def __init__(self):
        self.shipments = {}
        self.idempotency_records = {}
        self.lock = RLock()

    def load_data(self):
        shipments = {}

        with DATASET_PATH.open(encoding="utf-8") as file:
            for line in file:
                if not line.strip():
                    continue

                record = json.loads(line)
                record["status"] = "NDR_PENDING"
                record["opted_out"] = False
                record["actions"] = []

                shipments[record["awb"]] = record

        with self.lock:
            self.shipments = shipments
            self.idempotency_records.clear()

        return len(shipments)

    def get_shipment(self, awb: str):
        with self.lock:
            return deepcopy(self.shipments.get(awb))

    def list_shipments(self, page=1, limit=50):
        if page < 1 or not 1 <= limit <= 50:
            raise ValueError("Invalid pagination parameters")

        with self.lock:
            records = list(self.shipments.values())

            start = (page - 1) * limit
            end = start + limit

            return {
                "items": deepcopy(records[start:end]),
                "page": page,
                "limit": limit,
                "total": len(records),
                "has_more": end < len(records),
            }

    def execute_action(
        self,
        awb,
        action,
        payload,
        idempotency_key,
    ):
        fingerprint = hashlib.sha256(
            json.dumps(
                {
                    "awb": awb,
                    "action": action,
                    "payload": payload,
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()

        with self.lock:
            existing = self.idempotency_records.get(
                idempotency_key
            )

            if existing:
                if existing["fingerprint"] != fingerprint:
                    raise ValueError("Idempotency key conflict")

                return deepcopy(existing["response"])

            shipment = self.shipments.get(awb)

            if shipment is None:
                raise KeyError("Shipment not found")

            if shipment["opted_out"] and action != "opt_out":
                raise ValueError("Customer opted out")

            if action == "reschedule":
                shipment["delivery_date"] = payload["delivery_date"]
                shipment["delivery_slot"] = payload["slot"]
                shipment["status"] = "REATTEMPT_SCHEDULED"

            elif action == "update_address":
                shipment["address"].update(payload)
                shipment["status"] = "ADDRESS_UPDATED"

            elif action == "confirm_rto":
                shipment["status"] = "RTO_CONFIRMED"

            elif action == "switch_prepaid":
                shipment["status"] = "PREPAID_REQUESTED"

            elif action == "opt_out":
                shipment["opted_out"] = True

            else:
                raise ValueError("Unsupported action")

            shipment["actions"].append({
                "action": action,
                "payload": deepcopy(payload),
                "timestamp": datetime.now(
                    timezone.utc
                ).isoformat(),
            })

            response = {
                "success": True,
                "awb": awb,
                "action": action,
                "status": shipment["status"],
            }

            self.idempotency_records[idempotency_key] = {
                "fingerprint": fingerprint,
                "response": deepcopy(response),
            }

            return response

    def get_timeline(self, awb):
        shipment = self.get_shipment(awb)

        if shipment is None:
            raise KeyError("Shipment not found")

        return shipment["actions"]


store = TMSStore()