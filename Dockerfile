FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app

RUN useradd --system --uid 10001 --user-group --create-home app \
    && mkdir -p /data \
    && chown app:app /data

USER app
ENV DATABASE_PATH=/data/ai_media_studio.db \
    UPLOAD_DIR=/data/uploads \
    VOICEVOX_BASE_URL=http://voicevox:50021

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
