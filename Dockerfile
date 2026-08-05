# ---- octobot Discord bot image ----
FROM python:3.11-slim

# Run as non-root for a smaller attack surface (the bot only talks to Discord).
RUN groupadd -r octo && useradd -r -g octo -m octo

WORKDIR /app

# Install deps first (better layer caching — only re-runs when requirements change).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy app source.
COPY bot.py ./
COPY cogs ./cogs

# Token is supplied at runtime via env (compose env_file / -e), never baked in.
USER octo
ENV PYTHONUNBUFFERED=1

CMD ["python", "bot.py"]
