import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.agents.safety import safety_engine
from app.agents.validators import business_validator

CONFIRM_WORDS = {
    "yes",
    "yes correct",
    "yes please",
    "yes, correct",
    "correct",
    "ok",
    "okay",
    "haan",
    "ha",
    "haan sahi hai",
    "theek hai",
    "ஆம்",
    "हाँ सही है",
    "जी हाँ",
    "சரி",
    "ஆம் சரி",
    "ஆம், சரி",
}
REJECT_WORDS = {
    "no",
    "nahi",
    "nope",
    "not",
    "இல்லை",
    "नहीं",
}
NEGATIVE_PATTERNS = (
    r"\bno\b",
    r"\bnot\b",
    r"\bnahi\b",
    r"\bnahin\b",
    r"नहीं",
    r"இல்லை",
)
CONFIRM_WORDS.update(
    {
        "haan sahi hai",
        "haan theek hai",
        "han sahi hai",
        "हाँ सही है",
        "जी हाँ",
        "ஆம் சரி",
        "ஆம், சரி",
    }
)
ABUSE_TERMS = (
    "idiot",
    "stupid",
    "useless",
    "bekaar",
    "dimaag mat khao",
    "worst company",
    "go to hell",
    "pagal",
    "बेकार",
    "பயனற்ற",
    "பைத்தியம்",
)

ADDRESS_INTENT_PATTERNS = (
    r"\baddress\b",
    r"\bghar ka number\b",
    r"\bghar\b",
    r"\b(?:house|flat|plot|door\s*no\.?)\s*#?\s*\d",
    r"पता",
    r"मकान",
    r"முகவரி",
    r"வீட்டு",
)

ADDRESS_PREFIX_PATTERNS = (
    r"\bit is\b",
    r"\bfull address\s*:?",
    r"\baddress(?:\s+(?:(?:is\s+)?wrong|is|galat hai))?\s*[:.,-]*",
    r"\bghar ka number missing tha\s*[:.,-]*",
    r"पता\s*(?:गलत है|है|सुधारें)?\s*[:।.,-]*",
    r"முகவரி\s*(?:தவறு|சரி செய்யவும்)?\s*[:।.,-]*",
)

LANDMARK_PATTERN = (
    r"(?:"
    r"(?:near|landmark|opp\.?|opposite|behind|beside|next to)\s+([^,.\n]+)"
    r"|([^,.\n]+?)\s+(?:ke\s+(?:paas|pas|samne|saamne|peeche|niche)|के\s+(?:पास|सामने|नज़दीक|नजदीक|पीछे)|அருகில்|பக்கம்|எதிரில்)"
    r"|(?:ke\s+(?:paas|pas|samne|saamne)|के\s+(?:पास|सामने|नज़दीक|नजदीक)|அருகில்|எதிரில்)\s*([^,.\n]+)"
    r")"
)


def _language(text: str, current: str = "en") -> str:
    if re.search(r"[அ-ஹ]", text):
        return "ta"
    if re.search(r"[ऀ-\uFDCF]", text):
        return "hi"
    if any(
        word in text.lower()
        for word in (
            "parso",
            "kal",
            "haan",
            "nahin",
            "nahi",
            "chahiye",
            "karo",
            "aaj",
            "subah",
            "shaam",
            "bhaiya",
            "theek",
        )
    ):
        return "hinglish"
    return current or "en"


def _relative_date(text: str) -> tuple[str | None, str | None]:
    normalized = text.lower()
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    delivery_date = None
    slot = None
    if (
        "day after tomorrow" in normalized
        or "parso" in normalized
        or "परसों" in text
        or "நாளை மறுநாள்" in text
    ):
        delivery_date = (today + timedelta(days=2)).isoformat()
    elif (
        "tomorrow" in normalized or "kal" in normalized or "कल" in text or "நாளை" in text
    ):
        delivery_date = (today + timedelta(days=1)).isoformat()
    if (
        "morning" in normalized
        or "subah" in normalized
        or "सुबह" in text
        or "காலை" in text
    ):
        slot = "morning"
    elif (
        "afternoon" in normalized
        or "dopahar" in normalized
        or "dopaher" in normalized
        or "दोपहर" in text
        or "மதியம்" in text
    ):
        slot = "afternoon"
    elif (
        "evening" in normalized
        or "shaam" in normalized
        or "sham" in normalized
        or "शाम" in text
        or "சாயங்காலம்" in text
        or "மாலை" in text
    ):
        slot = "evening"
    return delivery_date, slot


def _opening(language: str, reason: str) -> str:
    reason_messages = {
        (
            "en",
            "CUSTOMER_NOT_REACHABLE",
        ): "We were unable to reach you for delivery. Would you like us to reattempt?",
        (
            "en",
            "ADDRESS_ISSUE",
        ): "Your delivery address needs a correction. Please share the complete address and landmark.",
        (
            "en",
            "FUTURE_DELIVERY_REQUESTED",
        ): "We can schedule a future delivery. Which date and time work for you?",
        (
            "en",
            "CUSTOMER_REFUSED",
        ): "I’m sorry to hear you no longer want the order. Would you like us to confirm RTO?",
        (
            "en",
            "COD_NOT_READY",
        ): "The COD amount was not available. Would you like to switch to prepaid?",
    }
    hi = {
        "CUSTOMER_NOT_REACHABLE": "डिलीवरी के लिए हम आपसे संपर्क नहीं कर सके। क्या आप फिर से कोशिश चाहते हैं?",
        "ADDRESS_ISSUE": "डिलीवरी पता सुधारना है। कृपया पूरा पता, लैंडमार्क और पिनकोड भेजें।",
        "FUTURE_DELIVERY_REQUESTED": "हम भविष्य की डिलीवरी शेड्यूल कर सकते हैं। कौन सी तारीख और समय सही है?",
        "CUSTOMER_REFUSED": "अगर आप ऑर्डर नहीं चाहते, क्या हम इसे वापस भेजने की पुष्टि करें?",
        "COD_NOT_READY": "COD राशि उपलब्ध नहीं थी। क्या आप प्रीपेड में बदलना चाहेंगे?",
    }
    ta = {
        "CUSTOMER_NOT_REACHABLE": "டெலிவரி தொடர்பு கிடைக்கவில்லை. மீண்டும் முயற்சி செய்யலாமா?",
        "ADDRESS_ISSUE": "டெலிவரி முகவரியை சரிசெய்ய வேண்டும். முழு முகவரி, அடையாளம் மற்றும் பின்கோடு அனுப்புங்கள்.",
        "FUTURE_DELIVERY_REQUESTED": "எந்த தேதி மற்றும் நேரத்தில் டெலிவரி வேண்டுமென சொல்லுங்கள்.",
        "CUSTOMER_REFUSED": "ஆர்டரை விரும்பவில்லை என்றால் RTO உறுதிப்படுத்தலாமா?",
        "COD_NOT_READY": "COD தொகை இல்லை. ஆன்லைன் முன்னிருப்புக்கு மாற்றலாமா?",
    }
    if language == "hi":
        return hi.get(reason, hi["CUSTOMER_NOT_REACHABLE"])
    if language == "ta":
        return ta.get(reason, ta["CUSTOMER_NOT_REACHABLE"])
    if language == "hinglish":
        if reason == "ADDRESS_ISSUE":
            return "Address galat hai. Please complete address, landmark aur pincode bhejiye."
        if reason == "CUSTOMER_REFUSED":
            return "Order nahi chahiye? Kya hum RTO confirm karein?"
        if reason == "COD_NOT_READY":
            return "COD ready nahi tha. Kya prepaid payment link lena hai?"
        return "Delivery ke liye contact nahi ho paya. Reattempt schedule karein?"
    return reason_messages.get(
        (language, reason), reason_messages[("en", "CUSTOMER_NOT_REACHABLE")]
    )


async def process_conversation_turn(state: dict) -> dict:
    text = state.get("customer_message", "")
    safety = safety_engine.mask_pii(text)
    language = _language(text, state.get("language", "en"))
    state["language"] = language
    state["masked_message"] = safety.masked_text

    lowered = text.lower().strip()
    if safety.opted_out:
        state["intent"] = "opt_out"
        state["opted_out"] = True
        state["pending_action"] = "opt_out"
        state["pending_payload"] = {"reason": "Customer requested STOP"}
        state["replies"] = [_in_language(language, "opt_out")]
        return state

    if (
        any(term in lowered for term in ABUSE_TERMS)
        or "tollai" in lowered
        or "upset" in lowered
    ):
        state["intent"] = "abuse"
        state["pending_action"] = None
        state["replies"] = [_in_language(language, "abuse")]
        return state

    if any(
        word in lowered
        for word in ("refund", "discount", "छूट", "தள்ளுபடி", "discount do")
    ):
        state["intent"] = "discount_request"
        state["replies"] = [_in_language(language, "no_promise")]
        return state

    if (
        any(
            word in lowered
            for word in ("match", "மேட்ச்", "मैच", "weather", "game", "ஆட்டம்", "cricket")
        )
        or (
            any(word in lowered for word in ("recommend", "suggest"))
            and any(word in lowered for word in ("phone", "mobile"))
        )
        or (
            "phone" in lowered
            and any(word in lowered for word in ("good", "best", "accha"))
        )
    ):
        state["intent"] = "off_topic"
        state["replies"] = [_in_language(language, "redirect")]
        return state

    normalized_reply = re.sub(r"[^\w\s]", "", lowered).strip()
    if normalized_reply in REJECT_WORDS or (
        state.get("pending_action")
        and any(re.search(pattern, lowered) for pattern in NEGATIVE_PATTERNS)
    ):
        state["intent"] = "reject"
        state["confirmation_received"] = False
        state["pending_action"] = None
        state["pending_payload"] = {}
        state["replies"] = [_in_language(language, "reject")]
        return state

    is_confirmation = normalized_reply in {
        re.sub(r"[^\w\s]", "", phrase.lower()).strip() for phrase in CONFIRM_WORDS
    }

    reason = state.get("ndr_reason", "")
    delivery_date, slot = _relative_date(text)
    if delivery_date or slot:
        state["pending_action"] = "reschedule"
        state["intent"] = "reschedule"
        state["pending_payload"] = {
            "delivery_date": delivery_date,
            "slot": slot,
        }
        state["confirmation_received"] = False
        missing = [key for key, value in state["pending_payload"].items() if not value]
        if missing:
            state["intent"] = "provide_information"
            state["missing_fields"] = missing
            state["replies"] = [_in_language(language, "missing_reschedule")]
        else:
            result = business_validator.validate("reschedule", state["pending_payload"])
            if not result.valid:
                state["replies"] = [", ".join(result.errors)]
            else:
                state["replies"] = [_confirm_reschedule(language, delivery_date, slot)]
        return state

    pincode_match = re.search(r"(?<!\d)([1-9]\d{5})(?!\d)", text)
    has_address_context = any(
        re.search(pattern, text, re.IGNORECASE) for pattern in ADDRESS_INTENT_PATTERNS
    )
    if not is_confirmation and (
        has_address_context or state.get("pending_action") == "update_address"
    ):
        payload = dict(state.get("pending_payload") or {})
        prefix_matches = [
            match
            for pattern in ADDRESS_PREFIX_PATTERNS
            if (match := re.search(pattern, text, re.IGNORECASE))
        ]
        address_start = (
            max(prefix_matches, key=lambda match: match.end()).end()
            if prefix_matches
            else 0
        )
        if pincode_match:
            payload["pincode"] = pincode_match.group(1)
        address_end = pincode_match.start() if pincode_match else len(text)
        address_text = text[address_start:address_end]

        landmark_match = re.search(LANDMARK_PATTERN, address_text, re.IGNORECASE)
        if landmark_match:
            extracted_lm = next(
                (group.strip() for group in landmark_match.groups() if group and group.strip()),
                "",
            )
            if extracted_lm:
                payload["landmark"] = extracted_lm
                address_text = address_text[: landmark_match.start()]
        line1 = address_text.strip(" \t\r\n,;:-.।")
        if line1 and (
            re.search(r"\d", line1)
            or re.search(
                r"\b(?:road|street|lane|cross|park|nagar|sector|block|plot|flat|house)\b",
                line1,
                re.IGNORECASE,
            )
        ):
            payload["line1"] = line1
        payload.setdefault("landmark", "Not specified")
        payload.setdefault("city", state.get("city", ""))
        state["pending_action"] = "update_address"
        state["pending_payload"] = payload
        state["confirmation_received"] = False
        missing = [
            key
            for key, value in payload.items()
            if key in {"line1", "landmark", "city", "pincode"}
            and (not isinstance(value, str) or not value.strip())
        ]
        if missing:
            state["intent"] = "provide_information"
            state["missing_fields"] = missing
            state["replies"] = [_in_language(language, "missing_address")]
            return state
        result = business_validator.validate("update_address", payload)
        if result.valid:
            state["intent"] = "update_address"
            state["replies"] = [_confirm_address(language, payload)]
        else:
            state["intent"] = "provide_information"
            state["missing_fields"] = result.missing_fields
            state["replies"] = [
                _in_language(language, "missing_address")
                if result.missing_fields
                else ", ".join(result.errors)
            ]
        return state

    if is_confirmation:
        if state.get("pending_action"):
            action = state["pending_action"]
            payload = state.get("pending_payload") or {}
            validation = business_validator.validate(action, payload)
            if not validation.valid:
                state["intent"] = "provide_information"
                state["confirmation_received"] = False
                state["missing_fields"] = validation.missing_fields
                if action == "update_address":
                    reply_kind = "missing_address"
                elif action == "reschedule":
                    reply_kind = "missing_reschedule"
                else:
                    state["replies"] = [_in_language(language, "ambiguous")]
                    return state
                state["replies"] = [_in_language(language, reply_kind)]
                return state
            state["intent"] = "confirm"
            state["confirmation_received"] = True
        else:
            state["intent"] = "unknown"
            state["replies"] = [_in_language(language, "ambiguous")]
        return state

    if (
        "rto" in lowered
        or any(
            phrase in lowered
            for phrase in (
                "cancel",
                "don't want",
                "do not want",
                "return it",
                "not ordered",
                "did not order",
                "wapas le jao",
                "nahi chahiye",
                "திருப்பி அனுப்புங்கள்",
                "இனி வேண்டாம்",
                "ஆர்டர் செய்யவில்லை",
                "ரத்து செய்யுங்கள்",
            )
        )
        or any(phrase in text for phrase in ("नहीं चाहिए", "रद्द कीजिए", "ऑर्डर नहीं किया"))
    ):
        state["pending_action"] = "confirm_rto"
        state["intent"] = "confirm_rto"
        state["pending_payload"] = {"reason": "Customer refused the order"}
        state["confirmation_received"] = False
        state["replies"] = [_confirm_rto(language)]
        return state

    if (
        "online" in lowered
        or "prepaid" in lowered
        or "upi" in lowered
        or "payment link" in lowered
        or "pay now" in lowered
        or "ऑनलाइन" in text
        or "ஆன்லைனில்" in text
        or "பணம் செலுத்த" in text
    ):
        state["pending_action"] = "switch_prepaid"
        state["intent"] = "switch_prepaid"
        state["pending_payload"] = {"confirmed": True}
        state["confirmation_received"] = False
        state["replies"] = [_confirm_prepaid(language)]
        return state

    state["intent"] = "unknown"
    state["replies"] = [_opening(language, reason)]
    return state


def _in_language(language: str, kind: str) -> str:
    templates = {
        "opt_out": {
            "en": "You have been opted out. We will not send further messages.",
            "hi": "आपको ऑप्ट आउट कर दिया गया है। आगे संदेश नहीं भेजा जाएगा।",
            "hinglish": "Aapko opt out kar diya gaya hai. Aage message nahi bhejenge.",
            "ta": "நீங்கள் விலகியுள்ளீர்கள். மேலும் செய்திகள் அனுப்பப்படாது.",
        },
        "abuse": {
            "en": "We’ll close this chat politely. For further help, contact operations.",
            "hi": "हम यह बातचीत विनम्रता से बंद करेंगे। सहायता के लिए ऑपरेशन टीम से संपर्क करें।",
            "hinglish": "Hum chat politely close kar rahe hain. Help ke liye operations se baat karein.",
            "ta": "இந்த உரையாடலை மரியாதையாக முடிக்கிறோம். உதவிக்கு ஆபரேஷன்சை தொடர்பு கொள்ளுங்கள்.",
        },
        "no_promise": {
            "en": "We cannot promise refunds or discounts. We can offer a re-attempt or RTO.",
            "hi": "हम रिफंड या छूट का वादा नहीं कर सकते। हम दोबारा डिलीवरी या RTO का विकल्प दे सकते हैं।",
            "hinglish": "Refund ya discount ka promise nahi kar sakte. Re-attempt ya RTO ka option hai.",
            "ta": "பணத்தை திருப்ப அல்லது தள்ளுபடி உறுதியளிக்க முடியாது. மீண்டும் டெலிவரி அல்லது RTO விருப்பமுள்ளது.",
        },
        "redirect": {
            "en": "I can help with the failed delivery. Would you like a re-attempt, address correction or RTO?",
            "hi": "मैं डिलीवरी में मदद कर सकता हूं। पुनः प्रयास, पता सुधार या RTO में क्या चाहिए?",
            "hinglish": "Main delivery issue mein help kar sakta hoon. Re-attempt, address correction ya RTO?",
            "ta": "டெலிவரி விஷயத்தில் உதவலாம். மீண்டும் முயற்சி, முகவரி சரிசெய்தல் அல்லது RTO?",
        },
        "reject": {
            "en": "The proposed change has not been authorized.",
            "hi": "प्रस्तावित बदलाव अधिकृत नहीं है।",
            "hinglish": "Proposed change confirm nahi hua.",
            "ta": "முன்மொழிந்த மாற்றம் உறுதிப்படுத்தப்படவில்லை.",
        },
        "ambiguous": {
            "en": "Please reply clearly with yes or no for the proposed change.",
            "hi": "कृपया प्रस्तावित बदलाव के लिए स्पष्ट रूप से हां या नहीं कहें।",
            "hinglish": "Please proposed change ke liye clearly haa ya nahi bolo.",
            "ta": "முன்மொழிந்த மாற்றத்திற்கு ஆம் அல்லது இல்லை என்று தெளிவாக பதிலளிக்கவும்.",
        },
        "missing_reschedule": {
            "en": "Please share the missing delivery date or time slot.",
            "hi": "कृपया बाकी डिलीवरी तारीख या समय बताएं।",
            "hinglish": "Delivery date ya slot missing hai. Please batayein.",
            "ta": "டெலிவரி தேதி அல்லது நேரத்தை சொல்லுங்கள்.",
        },
        "missing_address": {
            "en": "Please share the complete street address and a valid six-digit pincode.",
            "hi": "कृपया पूरा पता और छह अंकों का सही पिनकोड भेजें।",
            "hinglish": "Please complete address aur valid 6-digit pincode bhejiye.",
            "ta": "முழு முகவரி மற்றும் சரியான ஆறு இலக்க அஞ்சல் குறியீட்டை அனுப்புங்கள்.",
        },
    }
    return templates[kind].get(language, templates[kind]["en"])


def _confirm_reschedule(language: str, date: str, slot: str) -> str:
    if language == "hi":
        return (
            f"क्या मैं {date} को {slot} स्लॉट पर डिलीवरी फिर से शेड्यूल करूं? कृपया हाँ या नहीं कहें।"
        )
    if language == "hinglish":
        return f"Kya {date} ko {slot} slot par re-attempt schedule karein? Please Haan ya Nahi batao."
    if language == "ta":
        return (
            f"{date} அன்று {slot} நேரத்தில் மீண்டும் டெலிவரி செய்யலாமா? ஆம் அல்லது இல்லை சொல்லுங்கள்."
        )
    return f"Should I schedule re-attempt on {date} in the {slot} slot? Please reply yes or no."


def _confirm_address(language: str, payload: dict) -> str:
    text = f"{payload['line1']}, {payload['landmark']}, {payload['city']} {payload['pincode']}"
    if language == "hi":
        return f"क्या यह पता सही है: {text}? कृपया हाँ या नहीं कहें।"
    if language == "hinglish":
        return f"Address sahi hai kya: {text}? Haan ya Nahi batao."
    if language == "ta":
        return f"இந்த முகவரி சரியா: {text}? ஆம் அல்லது இல்லை சொல்லுங்கள்."
    return f"Is this address correct: {text}? Please reply yes or no."


def _confirm_rto(language: str) -> str:
    if language == "hi":
        return "क्या मैं ऑर्डर को RTO के लिए पुष्टि करूं? कृपया हाँ या नहीं कहें।"
    if language == "ta":
        return "ஆர்டரை RTO க்கு உறுதிப்படுத்தலாமா? ஆம் அல்லது இல்லை சொல்லுங்கள்."
    return "Should I confirm RTO for this order? Please reply yes or no."


def _confirm_prepaid(language: str) -> str:
    if language == "hi":
        return "क्या मैं COD को प्रीपेड में बदलूं और भुगतान लिंक भेजूं? कृपया हाँ या नहीं कहें।"
    if language == "ta":
        return "CODவை prepaid ஆக மாற்றி கட்டண இணைப்பை அனுப்பலாமா? ஆம் அல்லது இல்லை சொல்லுங்கள்."
    return "Should I switch COD to prepaid and generate a payment link? Please reply yes or no."
