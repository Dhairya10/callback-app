FROM python:3.11-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SESSION_LOG_DIR=/data/sessions \
    DEBRIEF_HTTP_PORT=8082

COPY pyproject.toml uv.lock* ./agent/
RUN uv sync --project agent --no-dev

COPY . ./agent/

EXPOSE 8081 8082

CMD ["uv", "run", "--project", "agent", "python", "-m", "agent.main", "start"]
