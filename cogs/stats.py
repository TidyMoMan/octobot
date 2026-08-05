"""Stats cog — placeholder for the "WE MUST HAVE THE STATS" mandate.

This is boilerplate: wire up your real data source (DB, API, in-memory
counters) where the TODOs are. Slash command so it shows up in the client.
"""
import discord
from discord import app_commands
from discord.ext import commands


class Stats(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="stats", description="Show bot stats")
    async def stats(self, interaction: discord.Interaction) -> None:
        # TODO: replace with real metrics.
        guild_count = len(self.bot.guilds)
        latency = round(self.bot.latency * 1000)
        await interaction.response.send_message(
            f"Guilds: {guild_count}\nLatency: {latency} ms"
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Stats(bot))
