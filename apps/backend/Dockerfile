FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/apps/backend:/app

WORKDIR /app

# Non-root user matching host SQLite volume ownership (/var/lib/ai-l3, UID 1000:1000)
RUN groupadd --gid 1000 appuser \
    && useradd --uid 1000 --gid 1000 --create-home --shell /bin/sh appuser

# Install Python dependencies first for better layer caching
COPY apps/backend/requirements.txt ./apps/backend/requirements.txt
RUN pip install --no-cache-dir -r ./apps/backend/requirements.txt

# Copy backend code, prompt harness assets, MCP server, and seed menu
COPY agents ./agents
COPY instructions ./instructions
COPY mcp_server ./mcp_server
COPY policy ./policy
COPY skills ./skills
COPY templates ./templates
COPY apps/backend/app ./apps/backend/app
COPY apps/backend/data/menu.json ./apps/backend/data/menu.json

RUN mkdir -p /data && chown -R appuser:appuser /data /app

USER appuser
WORKDIR /app/apps/backend

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=127.0.0.1"]
