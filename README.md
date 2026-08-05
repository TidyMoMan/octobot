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

## Next steps

- Enable the `MESSAGE CONTENT` intent in the Discord Dev Portal (used by `!ping`).
- Implement real metrics in `cogs/stats.py`.
- Add cogs under `cogs/` — they're auto-loaded on startup.
