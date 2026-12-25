# syntax=docker/dockerfile:1
# Packages the lab 01 service. Build from the repository root:
#   docker build -f modules/12-production/deploy/Dockerfile -t agent-api .

FROM python:3.12-slim AS builder
# Pin tools by version: "latest" makes yesterday's build impossible to repeat.
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1 UV_PYTHON_DOWNLOADS=0
WORKDIR /app

# Dependencies change rarely and code changes often, so they get separate layers.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project

COPY aiprep ./aiprep
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-editable

# Only for Amazon Bedrock: --build-arg BEDROCK=1
ARG BEDROCK=0
RUN --mount=type=cache,target=/root/.cache/uv \
    if [ "$BEDROCK" = 1 ]; then uv pip install "anthropic[bedrock]"; fi


FROM python:3.12-slim
# An unprivileged user: a bug in a tool should not run as root.
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=builder /app/.venv ./.venv
COPY modules/12-production/labs/lab01_agent_api/solution.py ./service.py
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PORT=8080
USER app
EXPOSE 8080

# `exec` makes uvicorn PID 1, so it receives SIGTERM and can finish requests in flight.
# Keep-alive must outlast the load balancer's idle timeout (60s on an AWS ALB).
CMD ["sh", "-c", "exec uvicorn service:build_app --factory --host 0.0.0.0 --port ${PORT} --timeout-keep-alive 75 --timeout-graceful-shutdown 120"]
