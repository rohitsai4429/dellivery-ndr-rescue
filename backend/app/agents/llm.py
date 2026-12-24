import json
from datetime import datetime
from zoneinfo import ZoneInfo

from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel, Field

from app.agents.intents import Intent, Language
from app.agents.prompts import INTENT_EXTRACTION_PROMPT
from app.core.config import settings


class ExtractedData(BaseModel):
    delivery_date: str | None = None
    slot: str | None = None

    line1: str | None = None
    landmark: str | None = None
    city: str | None = None
    pincode: str | None = None

    reason: str | None = None


class IntentResult(BaseModel):
    language: Language
    intent: Intent

    confidence: float = Field(ge=0, le=1)

    extracted_data: ExtractedData = Field(default_factory=ExtractedData)


class LLMService:
    def __init__(self):
        self.model = None

    def get_model(self):

        if self.model is None:
            if not settings.google_api_key:
                raise RuntimeError("Google API key is not configured")

            self.model = ChatGoogleGenerativeAI(
                model=settings.llm_model,
                google_api_key=settings.google_api_key,
                temperature=0,
                timeout=30,
                max_retries=2,
            ).with_structured_output(IntentResult)

        return self.model

    async def extract_intent(
        self,
        masked_message: str,
        safe_context: dict | None = None,
    ) -> IntentResult:

        model = self.get_model()

        context = {
            "current_date": datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat(),
            "conversation_context": safe_context or {},
            "customer_message": masked_message,
        }

        result = await model.ainvoke(
            [
                ("system", INTENT_EXTRACTION_PROMPT),
                ("human", json.dumps(context, ensure_ascii=False)),
            ]
        )

        return IntentResult.model_validate(result)


llm_service = LLMService()
