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

- `bot.py` — entry point, intents, `!ping` command, auto-loads cogs, syncs slash commands on ready.
- `cogs/scrape.py` — `/scrape <channel> [limit]` dumps a channel's history to `data/scrape_<id>_<ts>.json` (and an ephemeral attachment).
- `cogs/scores.py` — the "stats" engine: parses `Season N Scores` messages, stores them in `data/scores.json`, and exposes query commands (see below).
- `cogs/stats.py` — legacy `/stats` stub (guild count + latency). Superseded by `scores.py`.
- `.env.example` — token template (copy to `.env`, never commit the real one).

## Commands

| Command | What it does |
| --- | --- |
| `!ping` | Health check (classic text command). |
| `/scrape <channel> [limit]` | Dump recent channel history to JSON. |
| `/ingest <channel> [limit]` | Parse a game channel's `Season N Scores` messages into the DB. |
| `/games` | List ingested game channels + their seasons. |
| `/seasons <channel>` | List seasons available for a channel. |
| `/standings <channel> <season>` | Show a season's placements + scores. |
| `/player <name>` | All of a player's finishes + total score. |
| `/leaderboard [channel] [top]` | Top players by score (all games or one). |

### Score message format

Each game type lives in its own channel. Scores are posted one season per message:

```
Season 12 Scores
 1st - CrimsonBlaze (10)
 2nd - azure_kid (7)
 3rd - GreenMachine (4)
 ...
```

The number in parentheses is that player's score for the game, capped at 10.
Placement supports arbitrary depth (1st … 64th+). Re-ingesting a channel is
idempotent (keyed by channel+season+placement).

## Docker (recommended for hosting)

```bash
cp .env.example .env        # paste your DISCORD_TOKEN
docker compose build
docker compose up -d        # tail logs with: docker compose logs -f
```

The image runs as a non-root user; the token comes only from `.env` via
`env_file` — never baked into the image. `restart: unless-stopped` keeps it
alive. The bot writes `data/` (scrape dumps, `scores.json`); that dir is a
named volume (`octobot_data`) so it survives rebuilds. Stop with
`docker compose down`.

## Next steps

- Enable the `MESSAGE CONTENT` intent in the Discord Dev Portal (needed by `!ping` and channel history reads).
- `/ingest` each game channel once to populate `data/scores.json`, then query with `/leaderboard` etc.
- Re-ingest any time new seasons are posted.
- Add cogs under `cogs/` — they're auto-loaded on startup.
