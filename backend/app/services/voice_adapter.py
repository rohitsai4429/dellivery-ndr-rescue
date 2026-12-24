from dataclasses import dataclass
from typing import ClassVar

from app.core.config import settings


@dataclass
class VoiceCallResult:
    provider: str
    simulated: bool
    status: str
    outcome: str
    transcript_summary: str


class SimulatedVoiceAdapter:
    """Simulated outbound voice escalation adapter.

    Does NOT place real phone calls. Triggered only after the permitted
    reminder workflow expires and only for customers who have not opted out.
    """

    SCRIPTS: ClassVar[dict[str, str]] = {
        "en": "Hello, this is a delivery reminder call. We tried reaching you on chat regarding your failed delivery. Please reply to reschedule, update your address, or confirm RTO.",
        "hi": "नमस्ते, यह डिलीवरी रिमाइंडर कॉल है। हम चैट पर संपर्क नहीं कर सके। कृपया रिशेड्यूल, पता सुधार या RTO के लिए जवाब दें।",
        "hinglish": "Namaste, yeh delivery reminder call hai. Chat par response nahi mila. Please reschedule, address update ya RTO ke liye reply karein.",
        "ta": "வணக்கம், இது டெலிவரி நினைவூட்டல் அழைப்பு. மீண்டும் டெலிவரி, முகவரி மாற்றம் அல்லது RTO-க்கு பதிலளிக்கவும்.",
    }

    async def place_escalation_call(
        self,
        *,
        language: str,
        ndr_reason: str,
        opted_out: bool,
        reminder_count: int,
    ) -> VoiceCallResult:
        if opted_out:
            raise ValueError("Cannot place voice escalation for an opted-out customer")
        if reminder_count < 1:
            raise ValueError(
                "Voice escalation requires completing the single-reminder workflow first"
            )
        script = self.SCRIPTS.get(language, self.SCRIPTS["en"])
        return VoiceCallResult(
            provider=settings.voice_provider or "simulated",
            simulated=True,
            status="completed_simulated",
            outcome="voicemail_left_simulated",
            transcript_summary=(
                f"[SIMULATED CALL - NO REAL TELEPHONY] Language={language}, "
                f"Reason={ndr_reason}. Script delivered: {script}"
            ),
        )


voice_adapter = SimulatedVoiceAdapter()
