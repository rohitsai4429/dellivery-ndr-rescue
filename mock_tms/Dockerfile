FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir \
    fastapi==0.168.3 \
    pydantic==2.14.4 \
    uvicorn==0.58.0

COPY mock_tms ./mock_tms

EXPOSE 8001

CMD ["sh", "-c", "uvicorn mock_tms.main:app --host 0.0.0.0 --port ${PORT:-8001}"]
