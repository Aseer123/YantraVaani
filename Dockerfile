FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY *.py index.html ./
COPY static static

ENV DEV_INSECURE_SSL=0 \
    GOOGLE_CLOUD_LOCATION=asia-south1 \
    PYTHONUNBUFFERED=1

CMD ["sh", "-c", "uvicorn server:app --host 0.0.0.0 --port ${PORT:-8080}"]
