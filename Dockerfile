# Step 1 builds the web page. Node and node_modules stay behind in this step.
FROM node:24-slim AS web
WORKDIR /app
COPY package.json package-lock.json ./
COPY web/package.json web/
COPY reporter/package.json reporter/
COPY lab/package.json lab/
RUN npm ci --workspace web
COPY web web
RUN npm run build --workspace web

# Step 2 is what runs.
FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 PYTHONUNBUFFERED=1 PATH=/app/backend/.venv/bin:$PATH
WORKDIR /app/backend

# The packages change rarely and our code often. In this order, Docker can reuse the slow part.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/src src
COPY backend/migrations migrations
COPY backend/prompts prompts
COPY backend/knowledge knowledge
COPY backend/models models
COPY backend/evals/results evals/results
RUN uv sync --frozen --no-dev

COPY lab/data /app/lab/data
COPY --from=web /app/web/dist /app/web/dist

# The server needs no rights beyond reading its own files.
RUN useradd --system --no-create-home faultnote
USER faultnote
EXPOSE 8000
CMD ["sh", "-c", "exec faultnote serve --host 0.0.0.0 --port ${PORT:-8000}"]
