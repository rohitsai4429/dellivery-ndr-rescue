from typing import Any, NotRequired, TypedDict


class AgentState(TypedDict):
    conversation_id: str
    shipment_id: str
    awb: str
    ndr_reason: str

    language: str
    status: str

    customer_message: str
    masked_message: NotRequired[str]

    intent: NotRequired[str]
    confidence: NotRequired[float]

    collected_data: dict[str, Any]
    missing_fields: NotRequired[list[str]]

    pending_action: NotRequired[str | None]
    pending_payload: NotRequired[dict[str, Any]]

    confirmation_received: bool
    opted_out: bool
    human_takeover: bool
    reminder_count: int

    validation_errors: NotRequired[list[str]]
    action_result: NotRequired[dict[str, Any]]
    brand_tone: NotRequired[str]
    city: NotRequired[str]
    allowed_actions: NotRequired[list[str]]
    supported_languages: NotRequired[list[str]]
    known_pii: NotRequired[dict[str, str]]
    used_llm: NotRequired[bool]
    llm_fallback: NotRequired[bool]
    payment_link: NotRequired[dict[str, Any] | None]

    replies: list[str]
