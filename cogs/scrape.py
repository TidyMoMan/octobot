"""Scrape cog — read channel history so messages can be inspected/saved.

Goal 1: basic channel read functionality. Pulls recent messages from a
channel and dumps them to a JSON file (under data/) plus an ephemeral
Discord attachment, so the raw chat can be inspected offline. This raw
dump is what feeds the score-parsing work in later goals.
"""
import json
import os
from datetime import datetime, timezone

import discord
from discord import app_commands
from discord.ext import commands

# Clamp how far back a single scrape can go, to avoid runaway history pulls.
MAX_SCRAPE = 2000

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")


def _message_to_record(msg: discord.Message) -> dict:
    """Flatten a Discord message into a plain dict we can dump as JSON."""
    return {
        "id": msg.id,
        "author": msg.author.name,
        "author_id": msg.author.id,
        "created_at": msg.created_at.astimezone(timezone.utc).isoformat(),
        "edited_at": (
            msg.edited_at.astimezone(timezone.utc).isoformat()
            if msg.edited_at
            else None
        ),
        "content": msg.content,
        "attachments": [a.url for a in msg.attachments],
        "reactions": [f"{r.emoji}:{r.count}" for r in msg.reactions],
    }


class Scrape(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(
        name="scrape",
        description="Dump recent messages from a channel to a JSON file.",
    )
    @app_commands.describe(
        channel="Channel to read history from",
        limit="How many recent messages to grab (default 100, max 2000)",
    )
    async def scrape(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel,
        limit: int = 100,
    ) -> None:
        if limit <= 0:
            await interaction.response.send_message(
                "limit must be a positive number.", ephemeral=True
            )
            return
        if limit > MAX_SCRAPE:
            limit = MAX_SCRAPE

        # Reading history can take a while for big limits — defer first.
        await interaction.response.defer(ephemeral=True)

        try:
            records = [
                _message_to_record(msg)
                async for msg in channel.history(limit=limit, oldest_first=False)
            ]
        except discord.Forbidden:
            await interaction.followup.send(
                f"I don't have permission to read {channel.mention}.",
                ephemeral=True,
            )
            return

        if not records:
            await interaction.followup.send(
                f"{channel.mention} has no readable messages.", ephemeral=True
            )
            return

        os.makedirs(DATA_DIR, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = os.path.join(DATA_DIR, f"scrape_{channel.id}_{stamp}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(records, f, indent=2, ensure_ascii=False)

        oldest = records[-1]["created_at"]
        newest = records[0]["created_at"]
        await interaction.followup.send(
            content=(
                f"Scraped **{len(records)}** messages from {channel.mention}.\n"
                f"Range: {oldest} → {newest}\n"
                f"Saved locally to `{path}`"
            ),
            file=discord.File(path),
            ephemeral=True,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Scrape(bot))
