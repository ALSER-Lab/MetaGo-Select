FROM python:3.13-slim

WORKDIR /app

# Install uv (fast dependency manager)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Copy dependency files first (better Docker caching)
COPY pyproject.toml uv.lock ./

# Install dependencies
RUN uv sync --frozen

# Copy project files
COPY . .

RUN groupadd --system metago && useradd --system --gid metago --home-dir /app metago \
    && mkdir -p /app/runtime /app/data/uploads \
    && chown -R metago:metago /app \
    && chmod +x /app/docker-entrypoint.sh

USER metago

EXPOSE 8000

ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["uv", "run", "python", "manage.py", "runserver", "0.0.0.0:8000", "--noreload"]
