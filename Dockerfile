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

# The bot writes runtime data (scrape dumps, scores.json) under /app/data and
# runs as non-root `octo`, so /app must be writable by that user. The COPY
# above drops files as root; fix ownership here (before the USER switch) or the
# bot's first DB write fails with PermissionError.
RUN mkdir -p /app/data && chown -R octo:octo /app

# Token is supplied at runtime via env (compose env_file / -e), never baked in.
USER octo
ENV PYTHONUNBUFFERED=1

CMD ["python", "bot.py"]
