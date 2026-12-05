FROM python:3.13-slim@sha256:2d44738ebf4ce5f63b9d9ea871e9c7cfdc0426f7b0c97cac915fd88ded1d86bb

ENV PYTHONUNBUFFERED=1 UV_NO_PROGRESS=1
WORKDIR /app/backend
RUN pip install --no-cache-dir uv==0.11.23
COPY backend/pyproject.toml backend/uv.lock ./
ARG INSTALL_HYBRID=0
ARG INSTALL_POSTGRES=0
ARG INSTALL_OCR=0
RUN if [ "$INSTALL_OCR" = "1" ]; then \
      DEBIAN_FRONTEND=noninteractive apt-get update \
      && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-ara \
      && rm -rf /var/lib/apt/lists/*; \
    fi
RUN if [ "$INSTALL_HYBRID" = "1" ] && [ "$INSTALL_OCR" = "1" ]; then \
      uv sync --locked --no-dev --no-install-project --extra postgres --extra semantic --extra ocr; \
    elif [ "$INSTALL_HYBRID" = "1" ]; then \
      uv sync --locked --no-dev --no-install-project --extra postgres --extra semantic; \
    elif [ "$INSTALL_POSTGRES" = "1" ] && [ "$INSTALL_OCR" = "1" ]; then \
      uv sync --locked --no-dev --no-install-project --extra postgres --extra ocr; \
    elif [ "$INSTALL_POSTGRES" = "1" ]; then \
      uv sync --locked --no-dev --no-install-project --extra postgres; \
    elif [ "$INSTALL_OCR" = "1" ]; then \
      uv sync --locked --no-dev --no-install-project --extra ocr; \
    else \
      uv sync --locked --no-dev --no-install-project; \
    fi
COPY backend/app ./app
COPY backend/evaluate_capstone.py ./evaluate_capstone.py
COPY data /app/data
COPY docs/rag-pg-demo-evaluation-results-v2.json /app/docs/rag-pg-demo-evaluation-results-v2.json
COPY frontend /app/frontend
RUN groupadd --system --gid 10001 tawzeefai \
    && useradd --system --uid 10001 --gid tawzeefai --home-dir /home/tawzeefai --create-home \
        --shell /usr/sbin/nologin tawzeefai \
    && mkdir -p /data \
    && chown 10001:10001 /data
ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1 TAWZEEF_DATABASE=/data/tawzeefai.sqlite3
USER 10001:10001
EXPOSE 8000
CMD ["/app/backend/.venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
