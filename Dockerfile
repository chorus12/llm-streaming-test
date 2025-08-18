FROM python:3.10.14-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Set working directory
WORKDIR /app

# Copy dependency files
COPY pyproject.toml uv.lock ./

# Create virtual environment and install dependencies
RUN uv sync --frozen

# Copy application files
COPY locustfile.py test_streaming.py utils.py ./
COPY config/ ./config/
COPY locust.conf locust-light.conf ./

# Set environment variables
ENV PATH="/app/.venv/bin:$PATH"

# Note: .env file not copied for security reasons
# Pass environment variables at runtime using:
# docker run --env-file .env <image>
# or
# docker run -e VLLM_API_KEY=your_key <image>

# Default command
CMD ["locust", "--config", "locust.conf"]
