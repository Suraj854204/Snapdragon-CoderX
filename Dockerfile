FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend
RUN useradd -u 1000 coderx && mkdir /data && chown -R coderx /data /app && git config --system --add safe.directory /repo
USER coderx
ENV CODERX_HOME=/data CODERX_LOG_DIR=/data/logs CODERX_BACKEND=ollama
WORKDIR /repo
EXPOSE 8000 8765
CMD ["uvicorn", "webhook_server:app", "--app-dir", "/app/backend", "--host", "0.0.0.0", "--port", "8000"]
