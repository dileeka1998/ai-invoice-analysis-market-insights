FROM python:3.13-slim-bookworm AS worker

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_THREAD_LIMIT=2
WORKDIR /app
RUN apt-get update \
    && apt-get install --no-install-recommends -y tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
COPY requirements-contracts.lock ./
COPY services/extraction/requirements.txt ./requirements-worker.txt
RUN pip install --no-cache-dir -r requirements-contracts.lock -r requirements-worker.txt
CMD ["python", "-m", "services.extraction.worker"]

FROM worker AS worker-code
COPY contracts/ ./contracts/
COPY research/ ./research/
COPY services/extraction/ ./services/extraction/

FROM worker AS model-deps
ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
COPY services/extraction/requirements-layoutlmv3.txt ./requirements-layoutlmv3.txt
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.10.0+cpu \
    && pip install --no-cache-dir -r requirements-layoutlmv3.txt
# PyTorch resolves the current username when it initializes its local cache.
RUN groupadd --gid 10001 extraction \
    && useradd --uid 10001 --gid 10001 --create-home extraction

FROM model-deps AS layoutlmv3
COPY --from=worker-code /app/contracts ./contracts/
COPY --from=worker-code /app/research ./research/
COPY --from=worker-code /app/services ./services/
USER extraction:extraction

FROM model-deps AS ensemble
COPY services/extraction/requirements-ensemble.txt ./
RUN pip install --no-cache-dir -r requirements-ensemble.txt
COPY --from=worker-code /app/contracts ./contracts/
COPY --from=worker-code /app/research ./research/
COPY --from=worker-code /app/services ./services/
COPY tools/ ./tools/
USER extraction:extraction

FROM worker-code AS ocr-rules
USER 10001:10001
