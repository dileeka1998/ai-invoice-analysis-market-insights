FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_THREAD_LIMIT=2
WORKDIR /app
RUN apt-get update \
    && apt-get install --no-install-recommends -y tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
COPY requirements-contracts.lock ./
COPY services/extraction/requirements.txt ./requirements-worker.txt
RUN pip install --no-cache-dir -r requirements-contracts.lock -r requirements-worker.txt

COPY contracts/ ./contracts/
COPY research/ ./research/
COPY services/extraction/ ./services/extraction/
USER 10001:10001
CMD ["python", "-m", "services.extraction.worker"]
