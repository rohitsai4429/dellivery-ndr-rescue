from enum import StrEnum


class Intent(StrEnum):
    RESCHEDULE = "reschedule"
    UPDATE_ADDRESS = "update_address"
    SWITCH_PREPAID = "switch_prepaid"
    CONFIRM_RTO = "confirm_rto"

    CONFIRM = "confirm"
    REJECT = "reject"
    PROVIDE_INFORMATION = "provide_information"

    OPT_OUT = "opt_out"
    ABUSE = "abuse"
    OFF_TOPIC = "off_topic"
    REFUND_REQUEST = "refund_request"
    DISCOUNT_REQUEST = "discount_request"
    HUMAN_SUPPORT = "human_support"
    UNKNOWN = "unknown"


class Language(StrEnum):
    ENGLISH = "en"
    HINDI = "hi"
    HINGLISH = "hinglish"
    TAMIL = "ta"


class ConversationStatus(StrEnum):
    ACTIVE = "active"
    COLLECTING_INFORMATION = "collecting_information"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    EXECUTING = "executing"
    RESOLVED = "resolved"
    CLOSED = "closed"
    OPTED_OUT = "opted_out"
    ESCALATED = "escalated"
