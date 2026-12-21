from fastapi import FastAPI

app = FastAPI(
    title="Dellivery NDR Rescue AI",
    version="0.1.0",
    description="AI-powered multilingual delivery recovery platform",
)


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "dellivery-ndr-rescue"
    }