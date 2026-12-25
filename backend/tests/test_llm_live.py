import pytest

from app.agents.intents import Intent
from app.agents.llm import llm_service
from app.agents.safety import safety_engine
from app.core.config import settings

pytestmark = pytest.mark.external


@pytest.mark.skipif(
    not settings.google_api_key,
    reason="Gemini API key not configured",
)
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "message, expected",
    [
        (
            "Please deliver tomorrow evening",
            Intent.RESCHEDULE,
        ),
        (
            "Kal shaam ko delivery kar dena",
            Intent.RESCHEDULE,
        ),
        (
            "कल सुबह डिलीवरी कर देना",
            Intent.RESCHEDULE,
        ),
        (
            "நாளை மாலை டெலிவரி செய்யுங்கள்",
            Intent.RESCHEDULE,
        ),
    ],
)
async def test_multilingual_intent(message, expected):

    safe = safety_engine.mask_pii(message)

    result = await llm_service.extract_intent(safe.masked_text)

    assert result.intent == expected
