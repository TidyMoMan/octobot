"""Octobot — basic Discord bot boilerplate (discord.py).

Run:
    python bot.py
Requires DISCORD_TOKEN in the environment (see .env.example).
"""
import os

import discord
from discord.ext import commands

# Load .env (local dev + docker compose env_file). No-op if file absent.
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

# Intents: enable what the bot actually needs. Privileged intents
# (members, presences) must be toggled on in the Discord Dev Portal.
intents = discord.Intents.default()
intents.message_content = True  # privileged — needed for !commands in messages

# Command prefix for classic text commands; also uses app (slash) commands.
bot = commands.Bot(command_prefix="!", intents=intents)


@bot.event
async def on_ready() -> None:
    print(f"Logged in as {bot.user} (id={bot.user.id})")
    print(f"Guilds: {len(bot.guilds)}")
    # Sync slash commands. We register commands globally (via @app_commands.command
    # decorators), but global commands can take up to an hour to become
    # interactive in a guild. To make them work INSTANTLY, copy the global tree
    # into each guild we're in and sync that guild — guild-scoped commands go
    # live immediately. `copy_global_to` + `sync(guild=...)` is the supported way.
    try:
        if bot.guilds:
            synced = 0
            for guild in bot.guilds:
                bot.tree.copy_global_to(guild=guild)
                g_commands = await bot.tree.sync(guild=guild)
                synced += len(g_commands)
            print(f"Synced {synced} slash command(s) to {len(bot.guilds)} guild(s)")
        else:
            synced = await bot.tree.sync()
            print(f"Synced {synced} global slash command(s)")
    except Exception as exc:  # noqa: BLE001 - surface sync failures, keep running
        print(f"Command sync failed: {exc}")
    print("------")


@bot.command(name="ping")
async def ping(ctx: commands.Context) -> None:
    """Health check."""
    await ctx.send(f"pong ({round(bot.latency * 1000)} ms)")


async def main() -> None:
    # Load extension cogs from ./cogs if present.
    cogs_dir = os.path.join(os.path.dirname(__file__), "cogs")
    if os.path.isdir(cogs_dir):
        for entry in os.listdir(cogs_dir):
            if entry.endswith(".py") and not entry.startswith("_"):
                await bot.load_extension(f"cogs.{entry[:-3]}")
    token = os.environ.get("DISCORD_TOKEN")
    if not token:
        raise RuntimeError("DISCORD_TOKEN not set (copy .env.example to .env)")
    async with bot:
        await bot.start(token)


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
