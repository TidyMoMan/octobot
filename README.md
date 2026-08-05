# octobot

Basic Discord bot boilerplate (Python + [discord.py](https://discordpy.readthedocs.io/)).

> "WE MUST HAVE THE STATS"

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then paste your DISCORD_TOKEN
python bot.py
```

## Layout

- `bot.py` — entry point, intents, `!ping` command, auto-loads cogs.
- `cogs/stats.py` — `/stats` slash command stub (the stats mandate).
- `.env.example` — token template (copy to `.env`, never commit the real one).

## Docker (recommended for hosting)

```bash
cp .env.example .env        # paste your DISCORD_TOKEN
docker compose build
docker compose up -d        # tail logs with: docker compose logs -f
```

The image runs as a non-root user; the token comes only from `.env` via
`env_file` — never baked into the image. `restart: unless-stopped` keeps it
alive. Stop with `docker compose down`.

## Next steps

- Enable the `MESSAGE CONTENT` intent in the Discord Dev Portal (used by `!ping`).
- Implement real metrics in `cogs/stats.py`.
- Add cogs under `cogs/` — they're auto-loaded on startup.
