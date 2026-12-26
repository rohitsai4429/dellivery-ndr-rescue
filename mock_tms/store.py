import hashlib
import json
import secrets
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock

DATASET_PATH = Path(__file__).resolve().parents[1] / "datasets" / "ndr_events.jsonl"
SYNTHETIC_DEMO_PATH = Path(__file__).resolve().parent / "synthetic_seed.jsonl"


def _tenant_bucket_key(tenant_key: str) -> str:
    return hashlib.sha256((tenant_key or "local-development").encode("utf-8")).hexdigest()


def _build_synthetic_records(count: int = 20) -> list[dict]:
    """Fallback synthetic NDR events when the private dataset is not present."""
    brands = [
        "AuraWear",
        "KromaSound",
        "VedaGlow",
        "UrbanStep",
        "HomeCraft",
    ]
    cities = [
        ("Bengaluru", "560001", "en"),
        ("Delhi", "110001", "hinglish"),
        ("Lucknow", "226001", "hi"),
        ("Chennai", "600001", "ta"),
        ("Mumbai", "400001", "en"),
    ]
    reasons = [
        ("CUSTOMER_NOT_REACHABLE", "Phone switched off"),
        ("ADDRESS_ISSUE", "Incomplete house number"),
        ("FUTURE_DELIVERY_REQUESTED", "Customer requested delivery later"),
        ("CUSTOMER_REFUSED", "Customer declined parcel at doorstep"),
        ("COD_NOT_READY", "Cash not ready during attempt"),
    ]
    records = []
    for idx in range(1, count + 1):
        city, pincode, lang = cities[(idx - 1) % len(cities)]
        reason_code, remark = reasons[(idx - 1) % len(reasons)]
        brand = brands[(idx - 1) % len(brands)]
        records.append(
            {
                "ndr_id": f"SYN-NDR-{idx:04d}",
                "awb": f"DLV-SYN-{idx:06d}",
                "brand": brand,
                "reason_code": reason_code,
                "courier_remark": remark,
                "attempt_no": 1,
                "attempted_at": datetime.now(UTC).isoformat(),
                "payment_mode": "COD",
                "cod_amount": 599 + (idx * 100) % 2400,
                "customer": {
                    "name": f"Demo Customer {idx}",
                    "phone": f"900000{idx:04d}",
                    "preferred_language": lang,
                },
                "address": {
                    "line1": f"Plot {idx}, Demo Main Road",
                    "city": city,
                    "pincode": pincode,
                },
                "items": [{"name": f"Sample Item {idx}", "qty": 1}],
                "simulated": True,
            }
        )
    return records


class TMSStore:
    def __init__(self):
        self._seed_shipments: dict[str, dict] = {}
        self._tenants: dict[str, dict] = {}
        self._tenant_idempotency: dict[str, dict] = {}
        self._synthetic_only = False
        self.lock = RLock()

    def enable_synthetic_only(self) -> int:
        with self.lock:
            self._synthetic_only = True
            return self.load_data()

    def load_data(self) -> int:
        shipments: dict[str, dict] = {}
        if not self._synthetic_only and DATASET_PATH.exists():
            with DATASET_PATH.open(encoding="utf-8") as file:
                for line in file:
                    if not line.strip():
                        continue
                    record = json.loads(line)
                    record["status"] = "NDR_PENDING"
                    record["opted_out"] = False
                    record["actions"] = []
                    shipments[record["awb"]] = record
        elif not self._synthetic_only and SYNTHETIC_DEMO_PATH.exists():
            with SYNTHETIC_DEMO_PATH.open(encoding="utf-8") as file:
                for line in file:
                    if not line.strip():
                        continue
                    record = json.loads(line)
                    record["status"] = "NDR_PENDING"
                    record["opted_out"] = False
                    record["actions"] = []
                    shipments[record["awb"]] = record
        else:
            for record in _build_synthetic_records(40):
                record["status"] = "NDR_PENDING"
                record["opted_out"] = False
                record["actions"] = []
                shipments[record["awb"]] = record

        with self.lock:
            self._seed_shipments = shipments
            self._tenants.clear()
            self._tenant_idempotency.clear()
        return len(shipments)

    def create_sandbox_tenant(self, name: str, idempotency_key: str) -> dict:
        fingerprint = hashlib.sha256(name.encode("utf-8")).hexdigest()
        with self.lock:
            existing = self._tenant_idempotency.get(idempotency_key)
            if existing:
                if existing["fingerprint"] != fingerprint:
                    raise ValueError("Idempotency key conflict")
                return deepcopy(existing["response"])
            api_key = secrets.token_urlsafe(32)
            response = {
                "tenant_id": f"mock-{secrets.token_hex(8)}",
                "name": name,
                "api_key": api_key,
                "simulated": True,
            }
            self._tenant_idempotency[idempotency_key] = {
                "fingerprint": fingerprint,
                "response": deepcopy(response),
            }
            self._ensure_tenant(api_key)
            return response

    def create_sandbox_ndr(
        self,
        reason_code: str,
        language: str,
        customer_name: str,
        tenant_key: str,
        idempotency_key: str,
    ) -> dict:
        fingerprint = hashlib.sha256(
            json.dumps(
                [reason_code, language, customer_name],
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        with self.lock:
            tenant = self._ensure_tenant(tenant_key)
            existing = tenant["idempotency_records"].get(idempotency_key)
            if existing:
                if existing["fingerprint"] != fingerprint:
                    raise ValueError("Idempotency key conflict")
                return deepcopy(existing["response"])

            index = len(tenant["shipments"]) + 1
            awb = f"DLV-MOCK-{secrets.token_hex(6).upper()}"
            record = {
                "ndr_id": f"MOCK-NDR-{index:06d}",
                "awb": awb,
                "brand": "Sandbox Test",
                "reason_code": reason_code,
                "courier_remark": "Sandbox-created synthetic NDR",
                "attempt_no": 1,
                "attempted_at": datetime.now(UTC).isoformat(),
                "payment_mode": "COD",
                "cod_amount": 999,
                "customer": {
                    "name": customer_name,
                    "phone": "9000000000",
                    "preferred_language": language,
                },
                "address": {
                    "line1": "1 Sandbox Road",
                    "city": "Bengaluru",
                    "pincode": "560001",
                },
                "items": [{"name": "Synthetic test item", "qty": 1}],
                "status": "NDR_PENDING",
                "opted_out": False,
                "actions": [],
                "simulated": True,
            }
            tenant["shipments"][awb] = record
            response = {
                "ndr_id": record["ndr_id"],
                "awb": awb,
                "simulated": True,
            }
            tenant["idempotency_records"][idempotency_key] = {
                "fingerprint": fingerprint,
                "response": deepcopy(response),
            }
            return response

    def register_webhook(self, url: str, tenant_key: str) -> dict:
        with self.lock:
            tenant = self._ensure_tenant(tenant_key)
            webhooks = tenant.setdefault("webhooks", [])
            if url not in webhooks:
                webhooks.append(url)
            return {"registered": True, "simulated": True}

    def _ensure_tenant(self, tenant_key: str) -> dict:
        bucket_key = _tenant_bucket_key(tenant_key)
        tenant = self._tenants.get(bucket_key)
        if tenant is None:
            if not self._seed_shipments:
                self.load_data()
            tenant = {
                "shipments": deepcopy(self._seed_shipments),
                "idempotency_records": {},
            }
            self._tenants[bucket_key] = tenant
        return tenant

    @property
    def shipments(self) -> dict[str, dict]:
        """Compatibility accessor for default local-development tenant."""
        with self.lock:
            return self._ensure_tenant("local-development")["shipments"]

    @property
    def idempotency_records(self) -> dict[str, dict]:
        """Compatibility accessor for default local-development tenant."""
        with self.lock:
            return self._ensure_tenant("local-development")["idempotency_records"]

    def seed_count(self) -> int:
        with self.lock:
            return len(self._seed_shipments)

    def tenant_count(self) -> int:
        with self.lock:
            return len(self._tenants)

    def get_shipment(self, awb: str, tenant_key: str = "local-development"):
        with self.lock:
            tenant = self._ensure_tenant(tenant_key)
            shipment = deepcopy(tenant["shipments"].get(awb))
            if shipment is not None:
                shipment["timeline"] = deepcopy(shipment.get("actions", []))
            return shipment

    def list_shipments(
        self,
        page: int = 1,
        per_page: int = 50,
        status: str = "open",
        awb: str | None = None,
        tenant_key: str = "local-development",
    ):
        if page < 1 or not 1 <= per_page <= 50:
            raise ValueError("Invalid pagination parameters")
        if status not in {"open", "closed"}:
            raise ValueError("Invalid NDR status")

        with self.lock:
            tenant = self._ensure_tenant(tenant_key)
            records = list(tenant["shipments"].values())
            if status == "open":
                records = [
                    record
                    for record in records
                    if record.get("status") in {"NDR_PENDING", "pending", "open"}
                ]
            else:
                records = [
                    record
                    for record in records
                    if record.get("status") not in {"NDR_PENDING", "pending", "open"}
                ]
            if awb:
                records = [record for record in records if record["awb"] == awb]
            start = (page - 1) * per_page
            end = start + per_page
            return {
                "items": deepcopy(records[start:end]),
                "page": page,
                "per_page": per_page,
                "total": len(records),
                "next_page": page + 1 if end < len(records) else None,
            }

    def execute_action(
        self,
        awb: str,
        action: str,
        payload: dict,
        idempotency_key: str,
        tenant_key: str = "local-development",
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
            tenant = self._ensure_tenant(tenant_key)
            existing = tenant["idempotency_records"].get(idempotency_key)

            if existing:
                if existing["fingerprint"] != fingerprint:
                    raise ValueError("Idempotency key conflict")
                return deepcopy(existing["response"])

            shipment = tenant["shipments"].get(awb)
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
                shipment["payment_link"] = {
                    "url": f"https://payments.example.invalid/{awb}",
                    "simulated": True,
                }

            elif action == "opt_out":
                shipment["opted_out"] = True

            else:
                raise ValueError("Unsupported action")

            shipment["actions"].append(
                {
                    "action": action,
                    "payload": deepcopy(payload),
                    "timestamp": datetime.now(UTC).isoformat(),
                    "idempotency_key": idempotency_key,
                }
            )

            response = {
                "success": True,
                "awb": awb,
                "action": action,
                "status": shipment["status"],
            }
            if action == "switch_prepaid":
                response["payment_link"] = deepcopy(shipment["payment_link"])

            tenant["idempotency_records"][idempotency_key] = {
                "fingerprint": fingerprint,
                "response": deepcopy(response),
            }
            return response

    def get_timeline(self, awb: str, tenant_key: str = "local-development"):
        shipment = self.get_shipment(awb, tenant_key=tenant_key)
        if shipment is None:
            raise KeyError("Shipment not found")
        return shipment["actions"]


store = TMSStore()
