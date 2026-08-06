"""Scores cog — parse season standings from per-game channels and query them.

Goals 2 & 3: a SIMPLE database (one JSON object) + basic query commands.

Discord layout (per the user's spec):
  - Each GAME TYPE has its own channel.
  - Scores in a channel are posted one season per message, format:

        Season 12 Scores
         1st - userName (8)
         2nd - userName2 (5)
         ...

    The number in parentheses is that player's score for that game, CAPPED AT 10
    (we clamp on ingest so a stray 12 in chat becomes 10 in the DB). The
    placement (1st/2nd/...) is the rank within the season. Older messages that
    lack the (score) are accepted too — their score is recorded as null and
    counts as 0 for leaderboard sums.

  The parser walks a channel's history, pulls every "Season N Scores" message,
  and stores each placement as a record. Re-ingesting is idempotent: records
  are keyed by (channel, season, placement) so a slot is simply overwritten.

The DB is a single JSON object at data/scores.json:

    {
      "version": 1,
      "updated_at": "<iso>",
      "records": {
        "<channel_id>::<season>::<placement>": {
          "game_id": "...", "game": "channelname", "season": 12,
          "placement": 1, "ordinal": "1st", "player": "userName",
          "score": 8, "msg_id": ..., "msg_ts": "<iso>"
        },
        ...
      }
    }

Searching is rare, so we keep it a flat dict and query with list comprehensions.
No real DB, no dependency — minimalism over cleverness.
"""
import json
import os
import re
from datetime import datetime, timezone

import discord
from discord import app_commands
from discord.ext import commands

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
DB_PATH = os.path.join(DATA_DIR, "scores.json")

MAX_PLACEMENTS = 64     # arbitrary-but-large cap on placements per season

# Season headers in the wild are prefixed, e.g. "**The Octo-Games Season 14
# Scores**" — so we match "Season N" anywhere in the line, not anchored to the
# start. The trailing "scores?" is required so "Game Changes in Season 8" (no
# "score" word) does NOT get treated as a standings header.
HEADER_RE = re.compile(r"season\s+(\d+)\s+scores?\b", re.IGNORECASE)
PLACEMENT_RE = re.compile(r"^\s*(\d+)(st|nd|rd|th)\s*[-\u2013\u2014]\s*(.+)$")
SCORE_RE = re.compile(r"\((\d+)\)\s*$")  # trailing (score) on a placement line

# Discord renders **bold** and *italic* and `code` with markdown markers that
# are sent through in the message content. A bolded season header comes through
# as "**Season 12 Scores**" and a bolded score as "(**10**)", neither of which
# our matchers expect. Strip those markers (but NOT underscores — player names
# like azure_kid rely on them) before matching.
_MD_RE = re.compile(r"(\*\*|\*|`|__)")


def strip_markdown(text: str) -> str:
    """Remove Discord markdown wrappers (bold/italic/code) from a line.

    Underscores are deliberately left alone so names like azure_kid survive.
    """
    return _MD_RE.sub("", text)


def ordinal_suffix(n: int) -> str:
    """Return the correct ordinal suffix for an integer (11th, 21st, ...)."""
    if 10 <= (n % 100) <= 20:
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def parse_score(text: str):
    """Extract a trailing (score) from a placement line.

    Returns (player_name, score_or_None). The raw score is stored as-is — the
    live server uses scores well above 10 (e.g. 43, 83), so we do NOT clamp.
    """
    score = None
    m = SCORE_RE.search(text)
    if m:
        score = int(m.group(1))
        text = text[: m.start()].strip()
    return text.strip(), score


def _handle_placement(out, season, line):
    """If `line` is a valid placement, append (season, placement, ordinal, player, score)."""
    m = PLACEMENT_RE.match(line)
    if not m:
        return
    num = int(m.group(1))
    suffix = m.group(2).lower()
    if suffix != ordinal_suffix(num):
        return  # malformed ordinal, not a real placement line
    player, score = parse_score(m.group(3))
    if not player:
        return
    out.append((season, num, f"{num}{suffix}", player, score))


def parse_message(content: str, default_season=None):
    """Yield (season, placement, ordinal, player, score) tuples from a message.

    A "Season N Scores" line opens a season; following placement lines are
    attached to it until the next header. Lines whose ordinal suffix doesn't
    match the number (e.g. "1th") are skipped as non-placements.

    Two real-world wrinkles handled:
      - The first placement is often on the SAME line as the header
        (e.g. "Season 12 Scores 1st - name (10)"). The header sets the season
        and the remainder of that line is also parsed, so the top score isn't
        dropped.
      - If no "Season N" header is found (e.g. scoreboards titled
        "Total Number of Season Wins"), `default_season` is used so the
        placements still ingest instead of being silently dropped.
    """
    out = []
    current_season = None
    for line in content.splitlines():
        line = strip_markdown(line)
        header = HEADER_RE.search(line)
        if header:
            current_season = int(header.group(1))
            # Parse a placement that trails the header on the same line.
            _handle_placement(out, current_season, line[header.end():].strip())
            continue
        if current_season is None:
            continue
        _handle_placement(out, current_season, line)

    if not out and default_season is not None:
        # No "Season N" header found. Treat the whole message as one board
        # attributed to default_season (e.g. the channel name).
        for line in content.splitlines():
            _handle_placement(out, default_season, strip_markdown(line))
    return out


def _key(game_id, season, placement, player) -> str:
    # Include the player so tied placements (e.g. two 4th places in one season)
    # don't overwrite each other in the DB.
    return f"{game_id}::{season}::{placement}::{player}"


def load_db() -> dict:
    if os.path.exists(DB_PATH):
        with open(DB_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {"version": 1, "updated_at": None, "records": {}}


def save_db(db: dict) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    db["updated_at"] = datetime.now(timezone.utc).isoformat()
    with open(DB_PATH, "w", encoding="utf-8") as f:
        json.dump(db, f, indent=2, ensure_ascii=False)


async def ingest_channel(channel: discord.TextChannel, limit: int = 2000) -> tuple:
    """Scrape a channel, parse every season message, upsert into the DB.

    Returns (placements_stored, messages_scanned).
    """
    db = load_db()
    records = db["records"]
    scanned = 0
    stored = 0
    async for msg in channel.history(limit=limit, oldest_first=False):
        scanned += 1
        for season, placement, ordinal, player, score in parse_message(
            msg.content, default_season=channel.name
        ):
            if placement > MAX_PLACEMENTS:
                continue
            records[_key(channel.id, season, placement, player)] = {
                "game_id": str(channel.id),
                "game": channel.name,
                "season": season,
                "placement": placement,
                "ordinal": ordinal,
                "player": player,
                "score": score,
                "msg_id": msg.id,
                "msg_ts": msg.created_at.astimezone(timezone.utc).isoformat(),
            }
            stored += 1
    save_db(db)
    return stored, scanned


# --- Query helpers (operate on the records dict; cheap, O(n)) ----------------


def get_standings(records: dict, game_id, season: int) -> list:
    rows = [
        r for r in records.values()
        if r["game_id"] == str(game_id) and r["season"] == season
    ]
    return sorted(rows, key=lambda r: r["placement"])


def get_player(records: dict, name: str) -> list:
    target = name.lower()
    rows = [r for r in records.values() if r["player"].lower() == target]
    return sorted(rows, key=lambda r: (r["game"], r["season"], r["placement"]))


def get_leaderboard(records: dict, game_id=None, top: int = 15) -> list:
    totals = {}
    for r in records.values():
        if game_id is not None and r["game_id"] != str(game_id):
            continue
        p = r["player"]
        agg = totals.setdefault(
            p, {"score": 0, "first": 0, "second": 0, "third": 0, "finishes": 0}
        )
        agg["score"] += (r.get("score") or 0)
        agg["finishes"] += 1
        if r["placement"] == 1:
            agg["first"] += 1
        elif r["placement"] == 2:
            agg["second"] += 1
        elif r["placement"] == 3:
            agg["third"] += 1
    board = sorted(totals.items(), key=lambda kv: kv[1]["score"], reverse=True)
    return board[:top]


class Scores(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(
        name="ingest",
        description="Scrape a channel's season scores into the database.",
    )
    @app_commands.describe(
        channel="Channel that holds this game's scores",
        limit="How many recent messages to scan (default 2000)",
    )
    async def ingest(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel,
        limit: int = 2000,
    ) -> None:
        if limit <= 0:
            await interaction.response.send_message(
                "limit must be positive.", ephemeral=True
            )
            return
        await interaction.response.defer(ephemeral=True)
        try:
            stored, scanned = await ingest_channel(channel, limit)
        except discord.Forbidden:
            await interaction.followup.send(
                f"I can't read {channel.mention}.", ephemeral=True
            )
            return
        await interaction.followup.send(
            f"Ingested {channel.mention}: scanned {scanned} messages, "
            f"stored {stored} placements.\nDB: `{DB_PATH}`",
            ephemeral=True,
        )

    @app_commands.command(name="games", description="List ingested games/channels.")
    async def games(self, interaction: discord.Interaction) -> None:
        db = load_db()
        games = {}
        for r in db["records"].values():
            g = games.setdefault(r["game_id"], {"name": r["game"], "seasons": set()})
            g["seasons"].add(r["season"])
        if not games:
            await interaction.response.send_message(
                "No scores ingested yet. Use `/ingest <channel>`.", ephemeral=True
            )
            return
        lines = [
            f"# {g['name']} — {len(d['seasons'])} season(s): "
            f"{', '.join('S'+str(s) for s in sorted(d['seasons']))}"
            for g, d in games.items()
        ]
        await interaction.response.send_message(
            "**Ingested games**\n" + "\n".join(lines), ephemeral=True
        )

    @app_commands.command(
        name="seasons", description="List seasons available for a channel."
    )
    @app_commands.describe(channel="Channel to list seasons for")
    async def seasons(
        self, interaction: discord.Interaction, channel: discord.TextChannel
    ) -> None:
        db = load_db()
        seps = sorted(
            {r["season"] for r in db["records"].values() if r["game_id"] == str(channel.id)}
        )
        if not seps:
            await interaction.response.send_message(
                f"No seasons found for {channel.mention}.", ephemeral=True
            )
            return
        await interaction.response.send_message(
            f"**{channel.name}** seasons: " + ", ".join(f"S{s}" for s in seps),
            ephemeral=True,
        )

    @app_commands.command(
        name="standings", description="Show a season's standings for a channel."
    )
    @app_commands.describe(channel="Channel (game)", season="Season number, e.g. 12")
    async def standings(
        self, interaction: discord.Interaction, channel: discord.TextChannel, season: int
    ) -> None:
        db = load_db()
        rows = get_standings(db["records"], channel.id, season)
        if not rows:
            await interaction.response.send_message(
                f"No standings for {channel.mention} season {season}.",
                ephemeral=True,
            )
            return
        body = "\n".join(
            f"{r['ordinal']} — {r['player']} ({r['score']})" for r in rows
        )
        await interaction.response.send_message(
            f"**{channel.name} — Season {season}**\n```\n{body}\n```"
        )

    @app_commands.command(
        name="player", description="Show all of a player's placements + total score."
    )
    @app_commands.describe(name="Player name to look up")
    async def player(self, interaction: discord.Interaction, name: str) -> None:
        db = load_db()
        rows = get_player(db["records"], name)
        if not rows:
            await interaction.response.send_message(
                f"No placements found for `{name}`.", ephemeral=True
            )
            return
        total = sum(r.get("score") or 0 for r in rows)
        lines = [
            f"{r['game']} S{r['season']}: {r['ordinal']} — {r['player']} ({r['score']})"
            for r in rows
        ]
        body = "\n".join(lines)
        if len(body) > 1800:
            body = body[:1800] + "\n…(truncated)"
        await interaction.response.send_message(
            f"**{rows[0]['player']}** — {len(rows)} finish(es), {total} pts\n```\n{body}\n```"
        )

    @app_commands.command(
        name="leaderboard", description="Top players by score (optionally one game)."
    )
    @app_commands.describe(
        channel="Limit to this game's channel (optional)",
        top="How many to show (default 15)",
    )
    async def leaderboard(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel = None,
        top: int = 15,
    ) -> None:
        db = load_db()
        board = get_leaderboard(
            db["records"], game_id=(channel.id if channel else None), top=top
        )
        if not board:
            await interaction.response.send_message(
                "No scores to rank yet.", ephemeral=True
            )
            return
        lines = []
        for i, (name, agg) in enumerate(board, 1):
            lines.append(
                f"{i}. {name} — {agg['score']} pts "
                f"(1st x{agg['first']}/2nd x{agg['second']}/3rd x{agg['third']}, "
                f"{agg['finishes']} finishes)"
            )
        scope = channel.mention if channel else "all games"
        await interaction.response.send_message(
            f"**Leaderboard — {scope}**\n```\n" + "\n".join(lines) + "\n```"
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Scores(bot))
