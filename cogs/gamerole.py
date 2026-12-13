"""やってるゲーム Cog。"""

from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from bot_perms import (
    GAMEROLE_PANEL,
    ensure_channel_perms,
    ensure_guild_perms,
    log_missing_guild_perms,
)
from config import GUILD_ID
from gamerole import config as cfg
from gamerole import messages as msg
from gamerole.config import GameItem
from gamerole.store import get_store
from logging_config import get_logger
from replies import defer_ephemeral, send_ephemeral

logger = get_logger(__name__)


def _is_admin(member: discord.Member) -> bool:
    from hub_permissions import is_feature_admin

    if is_feature_admin(member, cfg.GAMEROLE_ADMIN_ROLE_IDS):
        return True
    # ロール付け外しに使うため、ロール管理権限でも通常管理可
    return bool(member.guild_permissions.manage_roles)


def _emoji_key(emoji: discord.PartialEmoji | discord.Emoji | str) -> str:
    if isinstance(emoji, str):
        return emoji
    if emoji.id is not None:
        return f"<:{emoji.name}:{emoji.id}>" if not emoji.animated else f"<a:{emoji.name}:{emoji.id}>"
    return str(emoji)


def _item_by_emoji(emoji: discord.PartialEmoji | discord.Emoji | str) -> GameItem | None:
    key = _emoji_key(emoji)
    # カスタム絵文字は env に <:name:id> または name:id で書く想定。Unicode はそのまま
    for item in cfg.GAMEROLE_ITEMS:
        if item.emoji == key or item.emoji == str(emoji):
            return item
        # PartialEmoji の name だけ一致（Unicode）
        if getattr(emoji, "id", None) is None and item.emoji == getattr(emoji, "name", None):
            return item
        # env が生のカスタム ID 表記なしで name のみの場合は非対応。<:n:id> を推奨
        if getattr(emoji, "id", None) is not None:
            if item.emoji.endswith(f":{emoji.id}>") or item.emoji == str(emoji.id):
                return item
    return None


def _build_panel_content(items: tuple[GameItem, ...]) -> str:
    lines = [
        msg.MSG_PANEL_TITLE,
        "",
        msg.MSG_PANEL_INTRO,
        "",
        msg.MSG_PANEL_SECTION_LIST,
    ]
    for item in items:
        lines.append(f"{item.emoji} **{item.label}**")
    lines.extend(
        [
            "",
            msg.MSG_PANEL_SECTION_RULES,
            f"・{msg.MSG_PANEL_RULE_HIDE}",
            f"・{msg.MSG_PANEL_RULE_RECRUIT}",
        ]
    )
    return "\n".join(lines)


class GameroleCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.store = get_store()

    def _guild(self) -> discord.Guild | None:
        if GUILD_ID:
            return self.bot.get_guild(int(GUILD_ID))
        if self.bot.guilds:
            return self.bot.guilds[0]
        return None

    async def _admin_gate(self, interaction: discord.Interaction) -> bool:
        if not cfg.GAMEROLE_ENABLED:
            await send_ephemeral(interaction, msg.ADM_DISABLED)
            return False
        if not isinstance(interaction.user, discord.Member) or not _is_admin(interaction.user):
            await send_ephemeral(interaction, msg.ADM_NOT_ADMIN)
            return False
        return True

    gamerole = app_commands.Group(name="gamerole", description=msg.MSG_CMD_GROUP)

    async def install_hub_panel(self, guild: discord.Guild):
        """`/hub setup` および `/gamerole setup` 本体。"""
        from bot_perms import (
            format_perm_labels,
            missing_channel_perm_labels,
            missing_guild_perm_labels,
        )
        from hub.panel_setup import SetupResult

        items = cfg.GAMEROLE_ITEMS
        if not items:
            return SetupResult("gamerole", False, "GAMEROLE_ITEMS 空（`GR-ENV-02`）")
        channel_id = cfg.GAMEROLE_CHANNEL_ID
        channel = guild.get_channel(channel_id) if channel_id else None
        if channel is None and channel_id:
            try:
                fetched = await guild.fetch_channel(channel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                fetched = None
            channel = fetched
        if not isinstance(channel, discord.TextChannel):
            return SetupResult("gamerole", False, "CH未設定／取得失敗（`GR-ENV-01`）")
        g_miss = missing_guild_perm_labels(guild, "manage_roles")
        if g_miss:
            return SetupResult(
                "gamerole",
                False,
                f"権限不足 {format_perm_labels(g_miss)}（`GR-BOT-PERM-01`）",
            )
        missing = missing_channel_perm_labels(channel, *GAMEROLE_PANEL)
        if missing:
            return SetupResult(
                "gamerole",
                False,
                f"権限不足 {format_perm_labels(missing)}（`GR-BOT-PERM-02`）",
            )
        content = _build_panel_content(items)
        old_id = self.store.panel_message_id()
        old: discord.Message | None = None
        if old_id:
            try:
                old = await channel.fetch_message(int(old_id))
            except discord.HTTPException:
                old = None
        # 既存リアクションを残すため、設置済みなら content の edit のみ（再投稿しない）
        if old is not None:
            try:
                await old.edit(content=content)
            except discord.HTTPException as e:
                logger.warning(
                    "やってるゲームパネル edit失敗 old=%s err=%s code=GR-PANEL-02",
                    old.id,
                    e,
                )
                return SetupResult(
                    "gamerole",
                    False,
                    "編集失敗（リアクション維持のため再投稿しない・`GR-PANEL-02`）",
                )
            self.store.set_panel(message_id=old.id, channel_id=channel.id)
            return SetupResult("gamerole", True, f"#{channel.name}（編集のみ）")

        try:
            sent = await channel.send(content)
        except discord.HTTPException as e:
            logger.warning("パネル投稿失敗 err=%s code=GR-PANEL-02", e)
            return SetupResult("gamerole", False, "投稿失敗（`GR-PANEL-02`）")
        for item in items:
            try:
                await sent.add_reaction(item.emoji)
            except discord.HTTPException as e:
                logger.warning(
                    "絵文字先付け失敗 emoji=%s err=%s code=GR-REACT-01",
                    item.emoji,
                    e,
                )
        self.store.set_panel(message_id=sent.id, channel_id=channel.id)
        return SetupResult("gamerole", True, f"#{channel.name}")

    @gamerole.command(name="setup", description=msg.MSG_CMD_SETUP)
    async def setup_cmd(self, interaction: discord.Interaction) -> None:
        if not await self._admin_gate(interaction):
            return
        if interaction.guild is None:
            return
        if not await defer_ephemeral(interaction):
            return
        result = await self.install_hub_panel(interaction.guild)
        if result.ok:
            await send_ephemeral(interaction, msg.ADM_SETUP_OK)
        else:
            code = "GR-PANEL-02"
            if "GR-ENV-02" in result.detail:
                await send_ephemeral(interaction, msg.ADM_NO_ITEMS, persist=True)
                return
            if "GR-ENV-01" in result.detail:
                await send_ephemeral(interaction, msg.ADM_NO_CHANNEL, persist=True)
                return
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(detail=result.detail, code=code),
                persist=True,
            )

    @gamerole.command(name="sync", description=msg.MSG_CMD_SYNC)
    async def sync_cmd(self, interaction: discord.Interaction) -> None:
        if not await self._admin_gate(interaction):
            return
        items = cfg.GAMEROLE_ITEMS
        if not items:
            await send_ephemeral(interaction, msg.ADM_NO_ITEMS, persist=True)
            return
        panel = await self._fetch_panel(interaction.guild)
        if panel is None:
            await send_ephemeral(interaction, msg.ADM_NO_PANEL, persist=True)
            return
        ch = panel.channel
        if isinstance(ch, discord.abc.GuildChannel) and not await ensure_channel_perms(
            interaction, ch, "add_reactions", "view_channel", code="GR-BOT-PERM-02"
        ):
            return
        if not await defer_ephemeral(interaction):
            return
        present: set[str] = set()
        for reaction in panel.reactions:
            matched = _item_by_emoji(reaction.emoji)
            if matched is not None:
                present.add(matched.emoji)
            present.add(_emoji_key(reaction.emoji))
            present.add(str(reaction.emoji))
        added = 0
        for item in items:
            if item.emoji in present:
                continue
            try:
                await panel.add_reaction(item.emoji)
                added += 1
            except discord.HTTPException as e:
                logger.warning("sync 絵文字失敗 emoji=%s err=%s code=GR-REACT-02", item.emoji, e)
        await send_ephemeral(interaction, msg.ADM_SYNC_OK.format(count=added))

    @gamerole.command(name="status", description=msg.MSG_CMD_STATUS)
    async def status_cmd(self, interaction: discord.Interaction) -> None:
        if not await self._admin_gate(interaction):
            return
        items = cfg.GAMEROLE_ITEMS
        if not items:
            await send_ephemeral(interaction, msg.ADM_STATUS_EMPTY)
            return
        lines: list[str] = []
        for item in items:
            vis = ",".join(str(x) for x in item.visibility_ids) if item.visibility_ids else "-"
            lines.append(f"{item.emoji} `{item.role_id}` {item.label} 可視:{vis}")
        await send_ephemeral(
            interaction,
            msg.ADM_STATUS.format(count=len(items), preview="\n".join(lines)),
            persist=True,
        )

    @gamerole.command(name="strip-game-roles", description=msg.MSG_CMD_STRIP)
    @app_commands.describe(
        dry_run="true なら件数だけ表示",
        confirm="本番実行時は true（dry_run が false のとき必須）",
    )
    async def strip_cmd(
        self,
        interaction: discord.Interaction,
        dry_run: bool = True,
        confirm: bool = False,
    ) -> None:
        from hub_permissions import hub_senior_gate

        # dry_run／confirm 不足は通常管理。本番実行は上位
        if dry_run or not confirm:
            if not await self._admin_gate(interaction):
                return
        else:
            if not cfg.GAMEROLE_ENABLED:
                await send_ephemeral(interaction, msg.ADM_DISABLED)
                return
            if not await hub_senior_gate(interaction):
                return
        items = cfg.GAMEROLE_ITEMS
        if not items:
            await send_ephemeral(interaction, msg.ADM_NO_ITEMS, persist=True)
            return
        guild = interaction.guild
        if guild is None:
            await send_ephemeral(interaction, msg.ADM_FAIL.format(detail="ギルド外", code="GR-STRIP-02"))
            return
        if not dry_run and confirm and not await ensure_guild_perms(
            interaction, guild, "manage_roles", code="GR-BOT-PERM-01"
        ):
            return
        role_ids = {i.role_id for i in items}
        roles = [r for rid in role_ids if (r := guild.get_role(rid)) is not None]
        # chunk / ロール外しは時間がかかるので先に ack
        if not await defer_ephemeral(interaction):
            return
        if dry_run or not confirm:
            try:
                if guild.member_count and len(guild.members) < (guild.member_count or 0):
                    await guild.chunk()
            except Exception:
                logger.debug("strip: チャンクをスキップしました")
            members_hit = 0
            for member in guild.members:
                if member.bot:
                    continue
                if any(r.id in role_ids for r in member.roles):
                    members_hit += 1
            if dry_run:
                await send_ephemeral(
                    interaction,
                    msg.ADM_STRIP_DRY.format(members=members_hit, roles=len(roles)),
                    persist=True,
                )
                return
            await send_ephemeral(
                interaction,
                msg.ADM_STRIP_NEED_CONFIRM.format(roles=len(roles)),
                persist=True,
            )
            return
        ok = 0
        fail = 0
        try:
            if guild.member_count and len(guild.members) < (guild.member_count or 0):
                await guild.chunk()
        except Exception:
            logger.debug("strip: チャンクをスキップしました")
        for member in guild.members:
            if member.bot:
                continue
            to_remove = [r for r in member.roles if r.id in role_ids]
            if not to_remove:
                continue
            try:
                await member.remove_roles(*to_remove, reason="gamerole strip-game-roles")
                ok += 1
            except discord.HTTPException as e:
                fail += 1
                logger.warning("strip 失敗 member=%s err=%s code=GR-STRIP-03", member.id, e)
        await send_ephemeral(interaction, msg.ADM_STRIP_DONE.format(ok=ok, fail=fail))

    async def _fetch_panel(self, guild: discord.Guild | None) -> discord.Message | None:
        mid = self.store.panel_message_id()
        if mid is None or guild is None:
            return None
        channel_id = self.store.data.get("panel_channel_id") or cfg.GAMEROLE_CHANNEL_ID
        if not channel_id:
            return None
        channel = guild.get_channel(int(channel_id))
        if not isinstance(channel, discord.TextChannel):
            return None
        try:
            return await channel.fetch_message(mid)
        except discord.HTTPException:
            return None

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        await self._handle_reaction(payload, add=True)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent) -> None:
        await self._handle_reaction(payload, add=False)

    async def _handle_reaction(self, payload: discord.RawReactionActionEvent, *, add: bool) -> None:
        if not cfg.GAMEROLE_ENABLED:
            return
        mid = self.store.panel_message_id()
        if mid is None or payload.message_id != mid:
            return
        if payload.user_id == getattr(self.bot.user, "id", None):
            return
        item = _item_by_emoji(payload.emoji)
        if item is None:
            return
        guild = self.bot.get_guild(payload.guild_id) if payload.guild_id else None
        if guild is None:
            return
        role = guild.get_role(item.role_id)
        if role is None:
            logger.warning("ゲームロール不在 role=%s code=GR-ROLE-01", item.role_id)
            return
        member = guild.get_member(payload.user_id)
        if member is None:
            try:
                member = await guild.fetch_member(payload.user_id)
            except discord.HTTPException:
                return
        if member.bot:
            return
        if not log_missing_guild_perms(
            logger,
            guild,
            "manage_roles",
            code="GR-BOT-PERM-01",
            context="ゲームロール付け外し",
        ):
            return
        try:
            if add:
                if role not in member.roles:
                    await member.add_roles(role, reason="gamerole reaction add")
            else:
                if role in member.roles:
                    await member.remove_roles(role, reason="gamerole reaction remove")
        except discord.HTTPException as e:
            logger.warning(
                "ゲームロール付け外し失敗 add=%s member=%s role=%s err=%s code=GR-ROLE-02",
                add,
                member.id,
                role.id,
                e,
            )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(GameroleCog(bot))
