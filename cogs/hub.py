"""hub 共通スラッシュ（初回セットアップ確認など）。"""

from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from bot_perms import audit_bot_perms, format_bot_perms_audit
from hub import messages as msg
from hub.panel_setup import format_setup_results, run_hub_setup
from hub_permissions import hub_admin_gate
from replies import defer_ephemeral, send_ephemeral


class HubCog(commands.Cog):
    hub = app_commands.Group(name="hub", description=msg.MSG_CMD_GROUP)

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @hub.command(name="check-perms", description=msg.MSG_CMD_CHECK_PERMS)
    async def check_perms(self, interaction: discord.Interaction) -> None:
        if not await hub_admin_gate(interaction):
            return
        guild = interaction.guild
        if guild is None:
            await send_ephemeral(interaction, msg.MSG_GUILD_ONLY, persist=True)
            return
        # CH 数が多いと fetch が 3 秒を超えうるので先に ack
        if not await defer_ephemeral(interaction):
            return
        audit = await audit_bot_perms(guild, intents=self.bot.intents)
        await send_ephemeral(
            interaction,
            format_bot_perms_audit(audit),
            persist=True,
        )

    @hub.command(name="setup", description=msg.MSG_CMD_SETUP)
    async def setup_cmd(self, interaction: discord.Interaction) -> None:
        if not await hub_admin_gate(interaction):
            return
        guild = interaction.guild
        if guild is None:
            await send_ephemeral(interaction, msg.MSG_GUILD_ONLY, persist=True)
            return
        if not await defer_ephemeral(interaction):
            return
        results = await run_hub_setup(self.bot, guild)
        await send_ephemeral(
            interaction,
            format_setup_results(results),
            persist=True,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(HubCog(bot))
