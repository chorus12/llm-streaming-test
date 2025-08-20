FROM python:3.10.14-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
WORKDIR /app
COPY pyproject.toml uv.lock ./

RUN uv sync --frozen

COPY src/ ./src/
COPY config/ ./config/

ENV PATH="/app/.venv/bin:$PATH"

CMD ["locust", "--locustfile", "src/locustfile.py", "--config", "config/locust.conf"]
