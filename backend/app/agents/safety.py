import re
from dataclasses import dataclass, field
from typing import ClassVar


@dataclass
class SafetyResult:
    masked_text: str
    pii_mapping: dict[str, str] = field(default_factory=dict)
    opted_out: bool = False


class SafetyEngine:
    PII_PATTERNS: ClassVar[dict[str, str]] = {
        "EMAIL": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
        "PHONE": r"(?<!\d)(?:\+91[-\s]?)?[6-9]\d{9}(?!\d)",
        "CARD": r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)",
        "PINCODE": r"(?<!\d)[1-9]\d{5}(?!\d)",
        "AWB": r"\b(?:DLV|AWB)[A-Z0-9-]{6,}\b",
        "UPI": r"\b[A-Za-z0-9._-]{2,}@[A-Za-z]{2,}\b",
        "NAME": r"(?i)(?<=\bmy name is\s)[A-Z][A-Za-z'-]*(?:\s+[A-Z][A-Za-z'-]*)?",
        "ADDRESS": r"(?i)\b(?:flat|house|plot|door no\.?|address is|my address is)\s*[^.!?\n]{3,160}",
    }

    OPT_OUT_PATTERNS: ClassVar[list[str]] = [
        r"^\s*stop\s*[.!]*\s*$",
        r"\bunsubscribe\b",
        r"\bdo not contact\b",
        r"\bdon't contact\b",
        r"\bstop (?:messaging|contacting|calling)\b",
        r"\bmessage mat karo\b",
        r"\bcontact mat karo\b",
        r"\bmessage mat bhejo\b",
        r"\bstop\b.*\b(?:message|messages|bhejna)\b",
        r"\b(?:message|msg|sms|bhejna)\s+band\s+karo\b",
        r"मैसेज मत करो",
        r"संदेश मत भेजो",
        r"संदेश बंद करो",
        r"தொடர்பு கொள்ள வேண்டாம்",
        r"செய்தி அனுப்ப வேண்டாம்",
        r"செய்தி அனுப்பாதீர்கள்",
    ]

    def detect_opt_out(self, text: str) -> bool:
        normalized = text.strip().lower()

        return any(re.search(pattern, normalized) for pattern in self.OPT_OUT_PATTERNS)

    def mask_pii(
        self,
        text: str,
        known_values: dict[str, str] | None = None,
    ) -> SafetyResult:

        mapping = {}

        def replace_value(category, value):
            token = f"[{category}_{len(mapping) + 1}]"
            mapping[token] = value
            return token

        masked = text

        for category, value in sorted(
            (known_values or {}).items(),
            key=lambda item: len(item[1]),
            reverse=True,
        ):
            if value and value.lower() in masked.lower():
                token = replace_value(category, value)

                masked = re.sub(
                    re.escape(value),
                    lambda _, replacement=token: replacement,
                    masked,
                    flags=re.IGNORECASE,
                )

        for category, pattern in self.PII_PATTERNS.items():
            masked = re.sub(
                pattern,
                lambda match, category=category: replace_value(category, match.group()),
                masked,
            )

        return SafetyResult(
            masked_text=masked,
            pii_mapping=mapping,
            opted_out=self.detect_opt_out(text),
        )

    def restore_pii(
        self,
        text: str,
        mapping: dict[str, str],
    ) -> str:

        for token, value in mapping.items():
            text = text.replace(token, value)

        return text


safety_engine = SafetyEngine()
