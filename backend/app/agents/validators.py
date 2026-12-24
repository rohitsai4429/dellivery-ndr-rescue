import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import ClassVar
from zoneinfo import ZoneInfo


@dataclass
class ValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    missing_fields: list[str] = field(default_factory=list)


class BusinessValidator:
    VALID_SLOTS: ClassVar[set[str]] = {
        "morning",
        "afternoon",
        "evening",
    }

    REQUIRED_FIELDS: ClassVar[dict[str, list[str]]] = {
        "reschedule": ["delivery_date", "slot"],
        "update_address": ["line1", "landmark", "city", "pincode"],
        "confirm_rto": ["reason"],
        "switch_prepaid": [],
        "opt_out": [],
    }

    def validate(
        self,
        action: str,
        payload: dict,
        today: date | None = None,
    ) -> ValidationResult:

        errors = []

        if action not in self.REQUIRED_FIELDS:
            return ValidationResult(
                valid=False,
                errors=["Unsupported action"],
            )

        missing = [
            key
            for key in self.REQUIRED_FIELDS[action]
            if not isinstance(payload.get(key), str) or not payload[key].strip()
        ]

        if missing:
            return ValidationResult(
                valid=False,
                missing_fields=missing,
            )

        if action == "reschedule":
            today = today or datetime.now(ZoneInfo("Asia/Kolkata")).date()

            try:
                delivery_date = date.fromisoformat(payload["delivery_date"])

                if not today <= delivery_date <= (today + timedelta(days=3)):
                    errors.append("Delivery must be within the next 3 days")

                if delivery_date.weekday() == 6:
                    errors.append("Sunday delivery is unavailable")

            except (ValueError, TypeError):
                errors.append("Invalid delivery date")

            if payload["slot"] not in self.VALID_SLOTS:
                errors.append("Invalid delivery slot")

        elif action == "update_address":
            pincode = str(payload["pincode"])

            if not re.fullmatch(r"[1-9]\d{5}", pincode, flags=re.ASCII):
                errors.append("Invalid Indian pincode")

            if len(payload["line1"].strip()) < 3:
                errors.append("Incomplete address")

            if len(payload["landmark"].strip()) < 2:
                errors.append("Invalid landmark")

            if len(payload["city"].strip()) < 2:
                errors.append("Invalid city")

        return ValidationResult(
            valid=not errors,
            errors=errors,
            missing_fields=[],
        )


business_validator = BusinessValidator()
