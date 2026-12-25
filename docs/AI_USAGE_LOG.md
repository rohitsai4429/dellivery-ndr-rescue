# AI Usage Log

- Gemini 3.5 Flash Lite is used only for masked structured intent extraction.
- API keys and raw shipment/customer records are not sent to Gemini.
- Day-1 implementation used deterministic fallback and rule-based nodes.
- Live Gemini tests consumed the configured API only for the explicit test set.
- No live quota was consumed by the 20-conversation deterministic smoke.
