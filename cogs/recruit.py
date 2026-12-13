"""募集パネル（VC 付き／募集のみ）。内部 custom_id は互換のため vc:* のまま。"""


from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands
from discord.ext import commands, tasks

from config import BOT_DISPLAY_NAME, GUILD_ID
from logging_config import get_logger
from hub_permissions import feature_admin_gate
from replies import ack_component, defer_ephemeral, delete_ephemeral, send_ephemeral
from recruit import messages as msg
from recruit.config import (
    CREATE_CATEGORY_ID,
    CREATE_COOLDOWN_SECONDS,
    EMPTY_GRACE_SECONDS,
    PANEL_CHANNEL_ID,
    RECRUIT_ADMIN_ROLE_IDS,
    RECRUIT_OTHER_CHANNEL_ID,
    TEXT_RECRUIT_TTL_SECONDS,
)
from recruit.create_view import (
    VcCreateButton,
    apply_occupied_count,
    create_room_view,
    format_auto_end_when,
    is_panel_message,
    panel_embed,
    recruit_embed,
    recruit_embed_for_room,
)
from recruit.edit_view import (
    VcEditButton,
    VcEndButton,
    VcPauseButton,
    VcResumeButton,
    recruit_room_view,
)
from recruit.join_view import VcJoinButton, VcTextJoinButton
from recruit.manage_view import (
    MemberPickView,
    VcManageButton,
    bot_can_move,
    can_manage_members,
    list_operable_members,
)
from recruit.board import (
    MODE_TEXT,
    MODE_VOICE,
    kind_label_with_mention,
    mention_content,
    resolve_board_channel,
    role_id_for_game_key,
)
from recruit.rooms import (
    Room,
    composed_room_name,
    count_human_members,
    load_rooms,
    save_rooms,
    unique_channel_name,
    vacant_remaining_seconds,
)

_NO_MENTIONS = discord.AllowedMentions.none()

logger = get_logger(__name__)


@dataclass
class _CreateResult:
    """部屋作成の結果。失敗時は ok=False。"""

    ok: bool
    moved: bool = False
    invite_url: str = ""
    channel_id: int = 0
    recruit_missing: bool = False
    text_only: bool = False


class RecruitCog(commands.Cog):
    """募集パネルから VC 付き／テキスト募集を出す。"""

    recruit = app_commands.Group(name="recruit", description=msg.MSG_GROUP_DESCRIPTION)

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._rooms: dict[int, Room] = {}
        self._grace_tasks: dict[int, asyncio.Task[None]] = {}
        self._creating: set[int] = set()
        self._cooldowns: dict[int, datetime] = {}
        self._owner_prompts: dict[int, list[discord.Interaction]] = {}
        self._active_names: dict[int, str] = {}
        self._embed_tasks: dict[int, asyncio.Task[None]] = {}
        self._ttl_tasks: dict[int, asyncio.Task[None]] = {}
        self._lock = asyncio.Lock()
        self._create_lock = asyncio.Lock()
        # 出し方 Select の Interaction（モーダル完了後に ephemeral を消す）
        self._mode_pick_interactions: dict[int, discord.Interaction] = {}

    async def cog_load(self) -> None:
        self.bot.add_dynamic_items(VcJoinButton)
        self.bot.add_dynamic_items(VcTextJoinButton)
        self.bot.add_dynamic_items(VcCreateButton)
        self.bot.add_dynamic_items(VcEditButton)
        self.bot.add_dynamic_items(VcManageButton)
        self.bot.add_dynamic_items(VcPauseButton)
        self.bot.add_dynamic_items(VcResumeButton)
        self.bot.add_dynamic_items(VcEndButton)
        self._rooms = load_rooms()
        if not self._text_ttl_watch.is_running():
            self._text_ttl_watch.start()
        if not self._voice_empty_watch.is_running():
            self._voice_empty_watch.start()

    async def cog_unload(self) -> None:
        self.bot.remove_dynamic_items(VcJoinButton)
        self.bot.remove_dynamic_items(VcTextJoinButton)
        self.bot.remove_dynamic_items(VcCreateButton)
        self.bot.remove_dynamic_items(VcEditButton)
        self.bot.remove_dynamic_items(VcManageButton)
        self.bot.remove_dynamic_items(VcPauseButton)
        self.bot.remove_dynamic_items(VcResumeButton)
        self.bot.remove_dynamic_items(VcEndButton)
        if self._text_ttl_watch.is_running():
            self._text_ttl_watch.cancel()
        if self._voice_empty_watch.is_running():
            self._voice_empty_watch.cancel()
        for task in list(self._grace_tasks.values()):
            task.cancel()
        self._grace_tasks.clear()
        for task in list(self._embed_tasks.values()):
            task.cancel()
        self._embed_tasks.clear()
        for task in list(self._ttl_tasks.values()):
            task.cancel()
        self._ttl_tasks.clear()

    def get_room(self, channel_id: int) -> Room | None:
        """管理中の部屋。無ければ None。"""
        return self._rooms.get(channel_id)

    async def resolve_voice_channel(self, channel_id: int) -> discord.VoiceChannel | None:
        """公開用。管理 UI から VC を解決する。"""
        return await self._resolve_voice_channel(channel_id)

    async def open_member_manage(self, interaction: discord.Interaction, channel_id: int) -> None:
        """募集埋め込みからメンバー操作 UI を開く。"""
        room = self._rooms.get(channel_id)
        if room is None:
            await send_ephemeral(interaction, msg.MSG_ROOM_GONE)
            return
        channel = await self._resolve_voice_channel(channel_id)
        if channel is None:
            await self._delete_room(channel_id, reason="メンバー操作時に VC が無かった")
            await send_ephemeral(interaction, msg.MSG_ROOM_GONE)
            return
        actor = channel.guild.get_member(interaction.user.id)
        if actor is None:
            await send_ephemeral(interaction, msg.MSG_MANAGE_FORBIDDEN)
            return
        if not can_manage_members(actor, room, channel):
            await send_ephemeral(interaction, msg.MSG_MANAGE_FORBIDDEN)
            return
        from bot_perms import MOVE_IN_VC, ensure_channel_perms

        if not await ensure_channel_perms(
            interaction,
            channel,
            *MOVE_IN_VC,
            code="VC-MNG-PERM-01",
            audience="user",
        ):
            return
        members = list_operable_members(channel, actor.id)
        view = MemberPickView(
            self,
            channel_id=channel_id,
            actor_id=actor.id,
            members=members,
        )
        await send_ephemeral(interaction, view.content(), view=view, persist=True)

    async def refresh_member_pick(
        self,
        interaction: discord.Interaction,
        *,
        channel_id: int,
        actor_id: int,
        page: int,
    ) -> None:
        """メンバー一覧を最新の在室状況で描き直す。"""
        if interaction.user.id != actor_id:
            await send_ephemeral(interaction, msg.MSG_MANAGE_FORBIDDEN)
            return
        if not await ack_component(interaction):
            return
        room = self._rooms.get(channel_id)
        if room is None:
            await send_ephemeral(interaction, msg.MSG_ROOM_GONE)
            return
        channel = await self._resolve_voice_channel(channel_id)
        if channel is None:
            await send_ephemeral(interaction, msg.MSG_ROOM_GONE)
            return
        members = list_operable_members(channel, actor_id)
        view = MemberPickView(
            self,
            channel_id=channel_id,
            actor_id=actor_id,
            members=members,
            page=page,
        )
        try:
            await interaction.edit_original_response(content=view.content(), view=view)
        except discord.HTTPException:
            logger.warning("メンバー一覧の再表示に失敗しました channel_id=%s", channel_id)

    async def manage_eject_member(
        self,
        interaction: discord.Interaction,
        *,
        channel_id: int,
        user_id: int,
    ) -> None:
        """対象を AFK へ移す。無ければ切断する。"""
        if not await self._defer_manage_action(interaction):
            return
        allowed, channel, target, err = await self._prepare_member_action(
            interaction,
            channel_id=channel_id,
            user_id=user_id,
        )
        if not allowed or channel is None or target is None:
            await self._finish_manage_action(interaction, err or msg.MSG_MANAGE_FAILED)
            return
        me = channel.guild.me
        if not bot_can_move(channel, me):
            await self._finish_manage_action(interaction, msg.MSG_MANAGE_BOT_CANT)
            return
        name = target.display_name or target.name or str(target.id)
        afk = channel.guild.afk_channel
        try:
            if (
                isinstance(afk, discord.VoiceChannel)
                and afk.id != channel.id
                and bot_can_move(afk, me)
            ):
                await target.move_to(afk, reason=f"{BOT_DISPLAY_NAME} のメンバー退出")
            else:
                await target.move_to(None, reason=f"{BOT_DISPLAY_NAME} のメンバー退出")
        except discord.Forbidden:
            logger.warning(
                "メンバー退出が拒否されました channel_id=%s user_id=%s",
                channel_id,
                user_id,
            )
            await self._finish_manage_action(interaction, msg.MSG_MANAGE_KICK_FAILED)
            return
        except discord.HTTPException:
            logger.exception(
                "メンバー退出に失敗しました channel_id=%s user_id=%s",
                channel_id,
                user_id,
            )
            await self._finish_manage_action(interaction, msg.MSG_MANAGE_KICK_FAILED)
            return
        await self._finish_manage_action(
            interaction,
            msg.MSG_MANAGE_KICK_DONE.format(name=name),
        )

    async def manage_move_member(
        self,
        interaction: discord.Interaction,
        *,
        channel_id: int,
        user_id: int,
        dest_id: int,
    ) -> None:
        """対象を指定 VoiceChannel へ移す。"""
        if not await self._defer_manage_action(interaction):
            return
        allowed, channel, target, err = await self._prepare_member_action(
            interaction,
            channel_id=channel_id,
            user_id=user_id,
        )
        if not allowed or channel is None or target is None:
            await self._finish_manage_action(interaction, err or msg.MSG_MANAGE_FAILED)
            return
        if dest_id == channel.id:
            await self._finish_manage_action(interaction, msg.MSG_MANAGE_MOVE_FAILED)
            return
        dest = channel.guild.get_channel(dest_id)
        if not isinstance(dest, discord.VoiceChannel):
            await self._finish_manage_action(interaction, msg.MSG_MANAGE_NO_DEST)
            return
        me = channel.guild.me
        if not bot_can_move(channel, me) or not bot_can_move(dest, me):
            await self._finish_manage_action(interaction, msg.MSG_MANAGE_BOT_CANT)
            return
        name = target.display_name or target.name or str(target.id)
        if target.voice is not None and target.voice.channel is not None:
            if target.voice.channel.id == dest.id:
                await self._finish_manage_action(
                    interaction,
                    msg.MSG_MANAGE_MOVE_DONE.format(name=name),
                )
                return
        try:
            await target.move_to(dest, reason=f"{BOT_DISPLAY_NAME} のメンバー移動")
        except discord.Forbidden:
            logger.warning(
                "メンバー移動が拒否されました channel_id=%s user_id=%s dest_id=%s",
                channel_id,
                user_id,
                dest_id,
            )
            await self._finish_manage_action(interaction, msg.MSG_MANAGE_MOVE_FAILED)
            return
        except discord.HTTPException:
            logger.exception(
                "メンバー移動に失敗しました channel_id=%s user_id=%s dest_id=%s",
                channel_id,
                user_id,
                dest_id,
            )
            await self._finish_manage_action(interaction, msg.MSG_MANAGE_MOVE_FAILED)
            return
        await self._finish_manage_action(
            interaction,
            msg.MSG_MANAGE_MOVE_DONE.format(name=name),
        )

    async def _defer_manage_action(self, interaction: discord.Interaction) -> bool:
        """メンバー操作の実行前に同じ ephemeral を応答済みにする。"""
        if interaction.response.is_done():
            return True
        try:
            await interaction.response.defer()
            return True
        except discord.HTTPException:
            logger.warning("メンバー操作の応答予約に失敗しました")
            return False

    async def _finish_manage_action(self, interaction: discord.Interaction, content: str) -> None:
        """操作結果で UI を閉じる。"""
        try:
            await interaction.edit_original_response(content=content, view=None)
        except discord.HTTPException:
            logger.warning("メンバー操作の結果表示に失敗しました")
            await send_ephemeral(interaction, content, persist=True)

    async def _prepare_member_action(
        self,
        interaction: discord.Interaction,
        *,
        channel_id: int,
        user_id: int,
    ) -> tuple[bool, discord.VoiceChannel | None, discord.Member | None, str | None]:
        """権限と在室を確認する。失敗時はメッセージ文言を返す。"""
        room = self._rooms.get(channel_id)
        if room is None:
            return False, None, None, msg.MSG_ROOM_GONE
        channel = await self._resolve_voice_channel(channel_id)
        if channel is None:
            await self._delete_room(channel_id, reason="メンバー操作実行時に VC が無かった")
            return False, None, None, msg.MSG_ROOM_GONE
        actor = channel.guild.get_member(interaction.user.id)
        if actor is None or not can_manage_members(actor, room, channel):
            return False, None, None, msg.MSG_MANAGE_FORBIDDEN
        if user_id == actor.id:
            return False, None, None, msg.MSG_MANAGE_TARGET_GONE
        target = channel.guild.get_member(user_id)
        if target is None or target.bot:
            return False, None, None, msg.MSG_MANAGE_TARGET_GONE
        voice = target.voice
        if voice is None or voice.channel is None or voice.channel.id != channel.id:
            return False, None, None, msg.MSG_MANAGE_TARGET_GONE
        return True, channel, target, None

    @recruit.command(name="ping", description=msg.MSG_CMD_PING)
    async def ping(self, interaction: discord.Interaction) -> None:
        await send_ephemeral(
            interaction,
            msg.MSG_PING.format(ms=round(self.bot.latency * 1000)),
        )

    async def install_hub_panel(
        self,
        guild: discord.Guild,
        *,
        fallback_channel: discord.TextChannel | None = None,
    ):
        """`/hub setup` および `/recruit panel` 本体。"""
        from bot_perms import (
            SEND_EMBED_PANEL,
            format_perm_labels,
            missing_channel_perm_labels,
        )
        from hub.panel_setup import SetupResult

        if self.bot.user is None:
            return SetupResult("recruit", False, "Bot 未準備")
        channel = await self._resolve_text_channel(PANEL_CHANNEL_ID) if PANEL_CHANNEL_ID else None
        if channel is None:
            channel = fallback_channel
        if channel is None:
            return SetupResult("recruit", False, "パネルCH未設定／取得失敗")
        if channel.guild is None or channel.guild.id != guild.id:
            return SetupResult("recruit", False, "ギルド不一致")
        missing = missing_channel_perm_labels(channel, *SEND_EMBED_PANEL)
        if missing:
            return SetupResult(
                "recruit",
                False,
                f"権限不足 {format_perm_labels(missing)}（`VC-PANEL-PERM-01`）",
            )

        candidates: list[discord.Message] = []
        seen: set[int] = set()
        try:
            pins = await channel.pins()
        except discord.HTTPException:
            pins = []
        for pinned in pins:
            if is_panel_message(pinned, self.bot.user.id) and pinned.id not in seen:
                candidates.append(pinned)
                seen.add(pinned.id)
        try:
            async for old in channel.history(limit=40):
                if old.id in seen:
                    continue
                if is_panel_message(old, self.bot.user.id):
                    candidates.append(old)
                    seen.add(old.id)
        except discord.HTTPException:
            logger.warning("旧パネル掃除の履歴取得に失敗しました channel_id=%s", channel.id)

        try:
            from fanpoint.panel_message import edit_or_repost_embed

            view = create_room_view()
            await edit_or_repost_embed(
                channel,
                candidates=candidates,
                embed=panel_embed(),
                view=view,
            )
            self.bot.add_view(view)
        except discord.HTTPException:
            logger.exception(
                "募集パネルの投稿に失敗しました code=VC-PANEL-01 channel_id=%s",
                channel.id,
            )
            return SetupResult("recruit", False, "投稿失敗（`VC-PANEL-01`）")
        return SetupResult("recruit", True, f"#{channel.name}")

    @recruit.command(name="panel", description=msg.MSG_CMD_PANEL)
    async def panel_cmd(self, interaction: discord.Interaction) -> None:
        if not await feature_admin_gate(interaction, RECRUIT_ADMIN_ROLE_IDS):
            return
        if not await defer_ephemeral(interaction):
            return
        fallback = (
            interaction.channel
            if isinstance(interaction.channel, discord.TextChannel)
            else None
        )
        guild = interaction.guild or self._target_guild()
        if guild is None:
            await send_ephemeral(interaction, msg.ADM_PANEL_FAILED, persist=True)
            return
        result = await self.install_hub_panel(guild, fallback_channel=fallback)
        if result.ok:
            await send_ephemeral(interaction, msg.MSG_PANEL_DONE)
        else:
            await send_ephemeral(
                interaction,
                msg.MSG_PANEL_CHANNEL_MISSING
                if "未設定" in result.detail
                else msg.ADM_PANEL_FAILED,
                persist=True,
            )

    def resolve_member(self, interaction: discord.Interaction) -> discord.Member | None:
        """ギルド内の Member を取る。"""
        if isinstance(interaction.user, discord.Member):
            return interaction.user
        guild = self._target_guild()
        if guild is None:
            return None
        return guild.get_member(interaction.user.id)

    def _target_guild(self) -> discord.Guild | None:
        if GUILD_ID is not None:
            return self.bot.get_guild(GUILD_ID)
        if len(self.bot.guilds) == 1:
            return self.bot.guilds[0]
        return None

    def _is_configured(self) -> bool:
        return RECRUIT_OTHER_CHANNEL_ID != 0

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        try:
            if not self._text_ttl_watch.is_running():
                self._text_ttl_watch.start()
            # ギルド／チャンネルキャッシュが揃ってから再同期する
            await asyncio.sleep(3)
            await self._reconcile_rooms()
        except Exception:
            logger.exception("部屋の再同期に失敗しました")

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        try:
            before_id = before.channel.id if before.channel is not None else None
            after_id = after.channel.id if after.channel is not None else None
            if member.bot:
                # Botの入退室でも、人間0人なら空室扱いを見直す
                if before_id in self._rooms:
                    await self._on_managed_leave(before_id)
                if after_id in self._rooms and after_id != before_id:
                    await self._on_managed_leave(after_id)
                return
            if before_id in self._rooms:
                await self._on_managed_leave(before_id)
            if after_id in self._rooms:
                self._cancel_grace(after_id)
                await self._on_managed_join(member, after_id)
        except Exception:
            logger.exception("ボイス状態の処理に失敗しました user_id=%s", member.id)

    async def join_managed_room(self, interaction: discord.Interaction, channel_id: int) -> None:
        """参加ボタン。ボイス接続中なら移し、未接続なら招待を出す。"""
        on_ephemeral = _is_ephemeral_message(interaction)
        if not on_ephemeral and not await defer_ephemeral(interaction):
            return
        channel = await self._resolve_voice_channel(channel_id)
        room = self._rooms.get(channel_id)
        if channel is None or room is None:
            if room is not None:
                await self._delete_room(channel_id, reason="参加時に VC が無かった")
            await self._respond_join(interaction, on_ephemeral, msg.MSG_ROOM_GONE, persist=True)
            return

        member = self.resolve_member(interaction)
        if member is not None:
            voice = member.voice
            if voice is not None and voice.channel is not None:
                if voice.channel.id == channel.id:
                    await self._respond_join(interaction, on_ephemeral, msg.MSG_JOIN_MOVED)
                    await self._clear_owner_prompts(channel_id)
                    return
                if await self._move_creator(member, channel):
                    await self._respond_join(interaction, on_ephemeral, msg.MSG_JOIN_MOVED)
                    return
                await self._respond_join(interaction, on_ephemeral, msg.MSG_MOVE_FAILED, persist=True)
                return

        url = await self._ensure_invite(room, channel)
        if not url:
            await self._respond_join(interaction, on_ephemeral, msg.MSG_INVITE_FAILED, persist=True)
            return
        await self._respond_join(
            interaction,
            on_ephemeral,
            msg.MSG_JOIN_LINK.format(url=url),
            persist=True,
        )
        if member is not None and member.id == room.owner_id:
            self._remember_owner_prompt(channel_id, interaction)

    async def _respond_join(
        self,
        interaction: discord.Interaction,
        on_ephemeral: bool,
        content: str,
        *,
        persist: bool = False,
    ) -> None:
        if on_ephemeral and not interaction.response.is_done():
            try:
                await interaction.response.edit_message(content=content, view=None)
                return
            except discord.HTTPException:
                logger.debug("参加エフェメラルの更新をスキップしました")
        await send_ephemeral(interaction, content, persist=persist)

    async def _ensure_invite(self, room: Room, channel: discord.VoiceChannel) -> str:
        if room.invite_url:
            return room.invite_url
        try:
            invite = await channel.create_invite(max_age=0, max_uses=0, unique=False)
        except discord.HTTPException:
            logger.exception("参加リンクの再発行に失敗しました channel_id=%s", channel.id)
            return ""
        room.invite_url = invite.url
        save_rooms(self._rooms)
        return invite.url

    async def complete_create_room(
        self,
        interaction: discord.Interaction,
        *,
        game_key: str,
        kind_label: str,
        mode: str,
        title: str,
        details: str,
        occupancy: int,
        already_deferred: bool = False,
    ) -> None:
        """モーダル送信後に VC 付き／募集のみを出し、ボードへ埋め込みを出す。"""
        if not already_deferred and not await defer_ephemeral(interaction):
            return
        member = self.resolve_member(interaction)
        if member is None:
            await self._clear_mode_pick(interaction.user.id)
            await send_ephemeral(interaction, msg.MSG_CREATE_FAILED, persist=True)
            return
        if not self._is_configured():
            await self._clear_mode_pick(member.id)
            await send_ephemeral(interaction, msg.MSG_NOT_CONFIGURED, persist=True)
            return
        if mode == MODE_VOICE and CREATE_CATEGORY_ID == 0:
            await self._clear_mode_pick(member.id)
            await send_ephemeral(interaction, msg.MSG_NOT_CONFIGURED, persist=True)
            return
        wait = self._cooldown_remaining(member.id)
        if wait > 0:
            await self._clear_mode_pick(member.id)
            await send_ephemeral(interaction, msg.MSG_COOLDOWN.format(seconds=wait), persist=True)
            return
        if member.id in self._creating:
            await send_ephemeral(interaction, msg.MSG_CREATING)
            return

        from bot_perms import (
            CREATE_VC_IN_CATEGORY,
            SEND_EMBED_PANEL,
            ensure_channel_perms,
        )

        recruit_ch = resolve_board_channel(member.guild)
        if recruit_ch is None:
            await self._clear_mode_pick(member.id)
            await send_ephemeral(interaction, msg.MSG_RECRUIT_MISSING, persist=True)
            return
        if not await ensure_channel_perms(
            interaction,
            recruit_ch,
            *SEND_EMBED_PANEL,
            code="VC-CREATE-PERM-01",
            audience="user",
        ):
            await self._clear_mode_pick(member.id)
            return
        if mode == MODE_VOICE:
            category = await self._resolve_category()
            if category is None:
                await self._clear_mode_pick(member.id)
                await send_ephemeral(interaction, msg.MSG_NOT_CONFIGURED, persist=True)
                return
            if not await ensure_channel_perms(
                interaction,
                category,
                *CREATE_VC_IN_CATEGORY,
                code="VC-CREATE-PERM-02",
                audience="user",
            ):
                await self._clear_mode_pick(member.id)
                return

        self._creating.add(member.id)
        try:
            if mode == MODE_TEXT:
                result = await self._build_text_recruit(
                    member,
                    game_key=game_key,
                    kind_label=kind_label,
                    title=title,
                    details=details,
                    occupancy=occupancy,
                )
            else:
                result = await self._build_room(
                    member,
                    game_key=game_key,
                    kind_label=kind_label,
                    title=title,
                    details=details,
                    occupancy=occupancy,
                )
            await self._send_create_result(interaction, result)
        except Exception:
            logger.exception("部屋作成中に例外が発生しました user_id=%s", member.id)
            await self._clear_mode_pick(member.id)
            await send_ephemeral(interaction, msg.MSG_CREATE_FAILED, persist=True)
        finally:
            self._creating.discard(member.id)

    def remember_mode_pick(self, user_id: int, interaction: discord.Interaction) -> None:
        """出し方 Select の Interaction を保持（モーダル後に消す）。"""
        self._mode_pick_interactions[int(user_id)] = interaction

    async def _clear_mode_pick(self, user_id: int) -> None:
        old = self._mode_pick_interactions.pop(int(user_id), None)
        if old is None:
            return
        try:
            await old.delete_original_response()
        except discord.HTTPException:
            try:
                await old.edit_original_response(content="…", view=None, embed=None)
            except discord.HTTPException:
                pass

    async def _send_create_result(
        self, interaction: discord.Interaction, result: _CreateResult
    ) -> None:
        await self._clear_mode_pick(interaction.user.id)
        if not result.ok:
            fail = msg.MSG_RECRUIT_MISSING if result.recruit_missing else msg.MSG_CREATE_FAILED
            await send_ephemeral(interaction, fail, persist=True)
            return
        if result.text_only:
            content = msg.MSG_CREATED_TEXT
            persist = False
        elif result.moved:
            content = msg.MSG_CREATED_MOVED
            persist = False
        else:
            content = (
                msg.MSG_CREATED_JOIN.format(url=result.invite_url)
                if result.invite_url
                else msg.MSG_CREATED
            )
            persist = bool(result.invite_url)
        await send_ephemeral(interaction, content, persist=persist)
        if result.channel_id:
            self._remember_owner_prompt(result.channel_id, interaction)

    async def complete_edit_room(
        self,
        interaction: discord.Interaction,
        *,
        channel_id: int,
        title: str,
        details: str,
        occupancy: int,
    ) -> None:
        """募集の部屋名・詳細・人数を更新する。"""
        if not await defer_ephemeral(interaction):
            return
        room = self._rooms.get(channel_id)
        if room is None:
            await send_ephemeral(interaction, msg.MSG_ROOM_GONE, persist=True)
            return
        if interaction.user.id != room.owner_id:
            await send_ephemeral(interaction, msg.MSG_EDIT_FORBIDDEN, persist=True)
            return
        if not room.can_edit:
            await send_ephemeral(interaction, msg.MSG_EDIT_UNSUPPORTED, persist=True)
            return

        if room.text_only:
            if occupancy < len(room.participants):
                await send_ephemeral(interaction, msg.MSG_CAPACITY_TOO_SMALL, persist=True)
                return
            room.title = title
            room.details = details
            room.occupancy = occupancy
            async with self._lock:
                save_rooms(self._rooms)
            display_name = composed_room_name(room.kind_label, title)
            if not await self._rewrite_recruit_embed(room, display_name, None):
                logger.warning("募集のみの埋め込み更新に失敗しました message_id=%s", room.message_id)
                await send_ephemeral(interaction, msg.MSG_EDIT_FAILED, persist=True)
                return
            await send_ephemeral(interaction, msg.MSG_EDIT_DONE)
            return

        channel = await self._resolve_voice_channel(channel_id)
        if channel is None:
            await self._delete_room(channel_id, reason="編集時に VC が無かった")
            await send_ephemeral(interaction, msg.MSG_ROOM_GONE, persist=True)
            return

        category = channel.category
        taken = {c.name for c in category.channels} if category is not None else set()
        taken.update(self._active_names.values())
        taken.discard(channel.name)
        new_name = unique_channel_name(composed_room_name(room.kind_label, title), taken)

        self._cancel_recruit_count(channel_id)
        try:
            edits: dict[str, object] = {"user_limit": occupancy}
            if new_name != channel.name:
                edits["name"] = new_name
            updated = await channel.edit(**edits, reason=f"{BOT_DISPLAY_NAME} の募集編集")
        except discord.HTTPException:
            logger.exception("部屋 VC の編集に失敗しました channel_id=%s", channel_id)
            await send_ephemeral(interaction, msg.MSG_EDIT_FAILED, persist=True)
            return

        room.title = title
        room.details = details
        room.occupancy = occupancy
        display_name = updated.name if isinstance(updated, discord.VoiceChannel) else new_name
        self._active_names[channel_id] = display_name
        async with self._lock:
            save_rooms(self._rooms)

        voice = updated if isinstance(updated, discord.VoiceChannel) else channel
        if not await self._rewrite_recruit_embed(room, display_name, voice):
            logger.warning("編集後の募集埋め込み更新に失敗したので再試行を予約 channel_id=%s", channel_id)
            self._schedule_recruit_count(channel_id)
        await send_ephemeral(interaction, msg.MSG_EDIT_DONE)

    async def complete_set_recruiting(
        self,
        interaction: discord.Interaction,
        *,
        channel_id: int,
        recruiting: bool,
    ) -> None:
        """募集の停止／再開。埋め込みは残し、参加リンクの有無だけ変える。"""
        if not await defer_ephemeral(interaction):
            return
        room = self._rooms.get(channel_id)
        if room is None:
            await send_ephemeral(interaction, msg.MSG_ROOM_GONE, persist=True)
            return
        if interaction.user.id != room.owner_id:
            await send_ephemeral(interaction, msg.MSG_EDIT_FORBIDDEN, persist=True)
            return
        if not room.can_edit:
            await send_ephemeral(interaction, msg.MSG_EDIT_UNSUPPORTED, persist=True)
            return

        if room.text_only:
            display_name = composed_room_name(room.kind_label, room.title)
            if room.recruiting == recruiting:
                await self._rewrite_recruit_embed(room, display_name, None)
                done = msg.MSG_RESUME_DONE if recruiting else msg.MSG_PAUSE_DONE
                await send_ephemeral(interaction, done)
                return
            room.recruiting = recruiting
            async with self._lock:
                save_rooms(self._rooms)
            if not await self._rewrite_recruit_embed(room, display_name, None):
                logger.warning("募集のみの状態更新に失敗しました message_id=%s", room.message_id)
                await send_ephemeral(interaction, msg.MSG_RECRUIT_TOGGLE_FAILED, persist=True)
                return
            done = msg.MSG_RESUME_DONE if recruiting else msg.MSG_PAUSE_DONE
            await send_ephemeral(interaction, done)
            return

        channel = await self._resolve_voice_channel(channel_id)
        if channel is None:
            await self._delete_room(channel_id, reason="募集切替時に VC が無かった")
            await send_ephemeral(interaction, msg.MSG_ROOM_GONE, persist=True)
            return

        if room.recruiting == recruiting:
            await self._rewrite_recruit_embed(room, channel.name, channel)
            done = msg.MSG_RESUME_DONE if recruiting else msg.MSG_PAUSE_DONE
            await send_ephemeral(interaction, done)
            return

        room.recruiting = recruiting
        async with self._lock:
            save_rooms(self._rooms)
        self._cancel_recruit_count(channel_id)
        if not await self._rewrite_recruit_embed(room, channel.name, channel):
            logger.warning(
                "募集状態の埋め込み更新に失敗したので再試行を予約 channel_id=%s",
                channel_id,
            )
            self._schedule_recruit_count(channel_id)
        done = msg.MSG_RESUME_DONE if recruiting else msg.MSG_PAUSE_DONE
        await send_ephemeral(interaction, done)

    async def complete_end_recruit(
        self,
        interaction: discord.Interaction,
        *,
        channel_id: int,
    ) -> None:
        """募集のみを手動終了する。"""
        if not await defer_ephemeral(interaction):
            return
        room = self._rooms.get(channel_id)
        if room is None:
            await send_ephemeral(interaction, msg.MSG_ROOM_GONE, persist=True)
            return
        if interaction.user.id != room.owner_id:
            await send_ephemeral(interaction, msg.MSG_EDIT_FORBIDDEN, persist=True)
            return
        if not room.can_edit or not room.text_only:
            await send_ephemeral(interaction, msg.MSG_EDIT_UNSUPPORTED, persist=True)
            return
        await self._finalize_recruit(room, reason="手動終了")
        await send_ephemeral(interaction, msg.MSG_END_DONE)

    async def toggle_text_join(
        self,
        interaction: discord.Interaction,
        message_id: int,
    ) -> None:
        """募集のみの参加／取消。作成者は不可。呼び出し前に ephemeral defer 済み想定。"""
        room = self._rooms.get(message_id)
        if room is None or not room.text_only:
            await send_ephemeral(interaction, msg.MSG_ROOM_GONE, persist=True)
            return
        if room.closed or not room.recruiting:
            await send_ephemeral(interaction, msg.MSG_TEXT_JOIN_CLOSED, persist=True)
            return
        user_id = interaction.user.id
        if user_id == room.owner_id:
            await send_ephemeral(interaction, msg.MSG_TEXT_JOIN_OWNER, persist=True)
            return

        members = room.participants
        if user_id in members:
            room.participant_ids = [uid for uid in members if uid != user_id]
            done = msg.MSG_TEXT_LEAVE_DONE
        else:
            if room.occupancy > 0 and len(members) >= room.occupancy:
                await send_ephemeral(interaction, msg.MSG_TEXT_JOIN_FULL, persist=True)
                return
            room.participant_ids = [*members, user_id]
            done = msg.MSG_TEXT_JOIN_DONE

        async with self._lock:
            save_rooms(self._rooms)
        display_name = composed_room_name(room.kind_label, room.title)
        if not await self._rewrite_recruit_embed(room, display_name, None):
            logger.warning("募集のみ参加の埋め込み更新に失敗しました message_id=%s", message_id)
            await send_ephemeral(interaction, msg.MSG_TEXT_JOIN_FAILED, persist=True)
            return
        await send_ephemeral(interaction, done)

    async def _build_text_recruit(
        self,
        member: discord.Member,
        *,
        game_key: str,
        kind_label: str,
        title: str,
        details: str,
        occupancy: int,
    ) -> _CreateResult:
        recruit = resolve_board_channel(member.guild)
        if recruit is None:
            logger.warning("募集ボードが見つかりません")
            return _CreateResult(ok=False, recruit_missing=True)

        name = composed_room_name(kind_label, title)
        auto_end = self._auto_end_label()
        participants = [member.id]
        embed = recruit_embed(
            name=name,
            mention=member.mention,
            details=details,
            kind_label=kind_label_with_mention(game_key, kind_label),
            occupied=len(participants),
            occupancy=occupancy,
            room_mention="",
            recruiting=True,
            auto_end_label=auto_end,
            member_ids=participants,
        )
        posted = await self._post_recruit(
            recruit,
            game_key=game_key,
            embed=embed,
            view_key=0,
            text_only=True,
        )
        if posted is None:
            return _CreateResult(ok=False)

        # view の custom_id は message_id が必要なので投稿後に付け直す
        try:
            await posted.edit(
                view=recruit_room_view(posted.id, recruiting=True, text_only=True),
                allowed_mentions=_NO_MENTIONS,
            )
        except discord.HTTPException:
            logger.exception("募集のみ埋め込みの View 更新に失敗しました message_id=%s", posted.id)
            try:
                await posted.delete()
            except discord.HTTPException:
                pass
            return _CreateResult(ok=False)

        room = Room(
            voice_channel_id=0,
            guild_id=member.guild.id,
            message_id=posted.id,
            recruit_channel_id=recruit.id,
            invite_url="",
            owner_id=member.id,
            occupied_once=True,
            created_at=time.time(),
            kind_label=kind_label,
            title=title,
            details=details,
            occupancy=occupancy,
            recruiting=True,
            text_only=True,
            role_id=role_id_for_game_key(game_key),
            participant_ids=participants,
        )
        async with self._lock:
            self._rooms[room.storage_key] = room
            save_rooms(self._rooms)
        self._schedule_text_ttl(room.storage_key)
        self._cooldowns[member.id] = datetime.now(timezone.utc)
        logger.info(
            "募集のみを投稿しました message_id=%s owner_id=%s game=%s",
            posted.id,
            member.id,
            kind_label,
        )
        return _CreateResult(ok=True, text_only=True)

    async def _build_room(
        self,
        member: discord.Member,
        *,
        game_key: str,
        kind_label: str,
        title: str,
        details: str,
        occupancy: int,
    ) -> _CreateResult:
        category = await self._resolve_category()
        if category is None:
            logger.warning("作成先カテゴリが見つかりません id=%s", CREATE_CATEGORY_ID)
            return _CreateResult(ok=False)

        recruit = resolve_board_channel(member.guild)
        if recruit is None:
            logger.warning("募集ボードが見つかりません")
            return _CreateResult(ok=False, recruit_missing=True)

        async with self._create_lock:
            taken = {channel.name for channel in category.channels}
            taken.update(self._active_names.values())
            name = unique_channel_name(composed_room_name(kind_label, title), taken)
            try:
                new_channel = await member.guild.create_voice_channel(
                    name=name,
                    category=category,
                    user_limit=occupancy,
                    reason=f"{BOT_DISPLAY_NAME} の募集部屋",
                )
            except discord.HTTPException:
                logger.exception("部屋 VC の作成に失敗しました")
                return _CreateResult(ok=False)
            self._active_names[new_channel.id] = name

        moved = await self._move_creator(member, new_channel)

        invite_url = ""
        if not moved:
            try:
                invite = await new_channel.create_invite(max_age=0, max_uses=0, unique=False)
                invite_url = invite.url
            except discord.HTTPException:
                logger.warning("作成者向けの招待を作れませんでした channel_id=%s", new_channel.id)

        occupied = count_human_members(new_channel.members)
        embed = recruit_embed(
            name=name,
            mention=member.mention,
            details=details,
            kind_label=kind_label_with_mention(game_key, kind_label),
            occupied=occupied,
            occupancy=occupancy,
            room_mention=new_channel.mention,
            recruiting=True,
        )
        posted = await self._post_recruit(
            recruit,
            game_key=game_key,
            embed=embed,
            view_key=new_channel.id,
            text_only=False,
        )
        if posted is None:
            await self._abandon_channel(new_channel, "募集埋め込みを出せなかった部屋")
            return _CreateResult(ok=False)

        room = Room(
            voice_channel_id=new_channel.id,
            guild_id=member.guild.id,
            message_id=posted.id,
            recruit_channel_id=recruit.id,
            invite_url=invite_url,
            owner_id=member.id,
            occupied_once=moved or count_human_members(new_channel.members) > 0,
            created_at=time.time(),
            kind_label=kind_label,
            title=title,
            details=details,
            occupancy=occupancy,
            recruiting=True,
            text_only=False,
            role_id=role_id_for_game_key(game_key),
        )
        async with self._lock:
            self._rooms[room.storage_key] = room
            save_rooms(self._rooms)
        if not room.occupied_once:
            self._schedule_vacant(new_channel.id)
        self._cooldowns[member.id] = datetime.now(timezone.utc)
        logger.info(
            "募集部屋を作成しました channel_id=%s owner_id=%s recruit_id=%s game=%s",
            new_channel.id,
            member.id,
            recruit.id,
            kind_label,
        )
        return _CreateResult(
            ok=True,
            moved=moved,
            invite_url=invite_url,
            channel_id=new_channel.id,
        )

    async def _post_recruit(
        self,
        recruit: discord.TextChannel,
        *,
        game_key: str,
        embed: discord.Embed,
        view_key: int,
        text_only: bool,
    ) -> discord.Message | None:
        # ロール通知は埋め込み「種類」内のメンション。本文には出さない
        ping_roles = bool(mention_content(game_key))
        mentions = (
            discord.AllowedMentions(everyone=False, users=False, roles=True)
            if ping_roles
            else _NO_MENTIONS
        )
        view = (
            None
            if text_only
            else recruit_room_view(view_key, recruiting=True, text_only=False)
        )
        try:
            return await recruit.send(
                embed=embed,
                view=view,
                allowed_mentions=mentions,
            )
        except discord.HTTPException:
            logger.exception("募集埋め込みの投稿に失敗しました")
            return None

    async def _move_creator(self, member: discord.Member, dest: discord.VoiceChannel) -> bool:
        """ボイス接続中なら部屋へ移す。未接続は Discord が入れない。"""
        refreshed = member.guild.get_member(member.id) or member
        voice = refreshed.voice
        if voice is None or voice.channel is None:
            return False
        if voice.channel.id == dest.id:
            return True
        try:
            await refreshed.move_to(dest, reason="募集部屋へ移動")
        except discord.Forbidden:
            logger.warning("作成者を部屋へ移す権限が無い user_id=%s", member.id)
            return False
        except discord.HTTPException:
            logger.warning(msg.MSG_MOVE_FAILED)
            return False
        await self._clear_server_mute(refreshed)
        return True

    async def _on_managed_join(self, member: discord.Member, channel_id: int) -> None:
        """初回入室を記録し、待ち部屋でのサーバーミュートを外す。"""
        room = self._rooms.get(channel_id)
        if room is None:
            return
        if not room.occupied_once:
            room.occupied_once = True
            save_rooms(self._rooms)
            await self._clear_server_mute(member)
        if member.id == room.owner_id:
            await self._clear_owner_prompts(channel_id)
        self._schedule_recruit_count(channel_id)

    async def _clear_server_mute(self, member: discord.Member) -> None:
        voice = member.voice
        if voice is None or not voice.mute:
            return
        try:
            await member.edit(mute=False, reason="募集部屋の入室")
        except discord.HTTPException:
            logger.warning("サーバーミュート解除に失敗しました user_id=%s", member.id)

    async def _on_managed_leave(self, channel_id: int) -> None:
        room = self._rooms.get(channel_id)
        channel = await self._resolve_voice_channel(channel_id)
        if channel is None:
            await self._delete_room(channel_id, reason="チャンネルが無い")
            return
        if count_human_members(channel.members) > 0:
            self._cancel_grace(channel_id)
            self._schedule_recruit_count(channel_id)
            return
        if room is None:
            self._cancel_grace(channel_id)
            return
        self._schedule_recruit_count(channel_id)
        if room.occupied_once:
            self._schedule_occupied_empty(channel_id)
            return
        self._schedule_vacant(channel_id)

    def _schedule_occupied_empty(self, channel_id: int) -> None:
        self._schedule_delete(channel_id, EMPTY_GRACE_SECONDS)

    def _schedule_vacant(self, channel_id: int) -> None:
        room = self._rooms.get(channel_id)
        if room is None or room.occupied_once:
            return
        self._schedule_delete(channel_id, vacant_remaining_seconds(room.created_at))

    def _schedule_delete(self, channel_id: int, delay: float) -> None:
        if channel_id in self._grace_tasks:
            return
        self._grace_tasks[channel_id] = asyncio.create_task(self._delayed_delete(channel_id, delay))

    def _cancel_grace(self, channel_id: int) -> None:
        task = self._grace_tasks.pop(channel_id, None)
        if task is None:
            return
        if task is asyncio.current_task():
            return
        task.cancel()

    def _schedule_recruit_count(self, channel_id: int) -> None:
        self._cancel_recruit_count(channel_id)
        self._embed_tasks[channel_id] = asyncio.create_task(self._refresh_recruit_count(channel_id))

    def _cancel_recruit_count(self, channel_id: int) -> None:
        task = self._embed_tasks.pop(channel_id, None)
        if task is None:
            return
        if task is asyncio.current_task():
            return
        task.cancel()

    async def _refresh_recruit_count(self, channel_id: int) -> None:
        try:
            await asyncio.sleep(0.4)
            room = self._rooms.get(channel_id)
            if room is None:
                return
            channel = await self._resolve_voice_channel(channel_id)
            if channel is None:
                return
            if room.can_edit:
                await self._rewrite_recruit_embed(room, channel.name, channel)
                return
            recruit = await self._resolve_text_channel(room.recruit_channel_id)
            if recruit is None:
                return
            try:
                message = await recruit.fetch_message(room.message_id)
            except discord.NotFound:
                return
            except discord.HTTPException:
                logger.exception("募集人数の取得に失敗しました message_id=%s", room.message_id)
                return
            if not message.embeds:
                return
            embed = message.embeds[0]
            if not apply_occupied_count(embed, count_human_members(channel.members)):
                return
            try:
                await message.edit(
                    embed=embed,
                    view=recruit_room_view(
                        channel_id,
                        recruiting=room.recruiting,
                        text_only=room.text_only,
                    ),
                    allowed_mentions=_NO_MENTIONS,
                )
            except discord.HTTPException:
                logger.exception("募集人数の更新に失敗しました message_id=%s", room.message_id)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("募集人数の更新に失敗しました channel_id=%s", channel_id)
        finally:
            if self._embed_tasks.get(channel_id) is asyncio.current_task():
                self._embed_tasks.pop(channel_id, None)

    def _auto_end_label(self, *, created_at: float | None = None) -> str | None:
        """自動終了の日時表示（M/d HH:mm）。終了後は出さない側で制御。"""
        if TEXT_RECRUIT_TTL_SECONDS <= 0:
            return None
        base = created_at if created_at and created_at > 0 else time.time()
        end_at = base + TEXT_RECRUIT_TTL_SECONDS
        return msg.MSG_EMBED_AUTO_END_VALUE.format(when=format_auto_end_when(end_at))

    async def _resolve_recruit_channel(self, room: Room) -> discord.TextChannel | None:
        """募集ボード CH。ギルド経由を優先して起動直後の取りこぼしを減らす。"""
        guild = self.bot.get_guild(room.guild_id)
        if guild is not None:
            ch = guild.get_channel(room.recruit_channel_id)
            if isinstance(ch, discord.TextChannel):
                return ch
            try:
                fetched = await guild.fetch_channel(room.recruit_channel_id)
            except discord.HTTPException as exc:
                logger.warning(
                    "募集ボードの取得に失敗しました guild=%s channel=%s status=%s code=%s",
                    room.guild_id,
                    room.recruit_channel_id,
                    exc.status,
                    exc.code,
                )
            else:
                if isinstance(fetched, discord.TextChannel):
                    return fetched
        return await self._resolve_text_channel(room.recruit_channel_id)

    async def _rewrite_recruit_embed(
        self,
        room: Room,
        channel_name: str,
        channel: discord.VoiceChannel | None,
    ) -> bool:
        """保存メタから募集埋め込みを書き直す。編集時は再メンションしない。"""
        if room.text_only:
            occupied = len(room.participants)
            room_mention = ""
            view_key = room.message_id
            auto_end = None if room.closed else self._auto_end_label(created_at=room.created_at)
        else:
            if channel is None and not room.closed:
                return False
            occupied = count_human_members(channel.members) if channel is not None else 0
            room_mention = channel.mention if channel is not None else ""
            view_key = room.voice_channel_id
            auto_end = None
        embed = recruit_embed_for_room(
            room,
            channel_name=channel_name,
            occupied=occupied,
            room_mention=room_mention,
            auto_end_label=auto_end,
        )
        if embed is None:
            logger.warning(
                "募集埋め込みを組み立てられない key=%s kind=%r closed=%s",
                room.storage_key,
                room.kind_label,
                room.closed,
            )
            return False
        recruit = await self._resolve_recruit_channel(room)
        if recruit is None:
            logger.warning(
                "募集ボード CH が解決できない guild=%s channel=%s",
                room.guild_id,
                room.recruit_channel_id,
            )
            return False
        try:
            message = await recruit.fetch_message(room.message_id)
        except discord.NotFound:
            logger.warning(
                "募集メッセージが無い channel=%s message=%s",
                room.recruit_channel_id,
                room.message_id,
            )
            return False
        except discord.HTTPException:
            logger.exception("募集埋め込みの取得に失敗しました message_id=%s", room.message_id)
            return False
        # 終了時は view=None でボタンを外す（components=[]）
        view: discord.ui.View | None
        if room.closed:
            view = None
        else:
            view = recruit_room_view(
                view_key,
                recruiting=room.recruiting,
                text_only=room.text_only,
                closed=False,
            )
        try:
            await message.edit(
                embed=embed,
                view=view,
                allowed_mentions=_NO_MENTIONS,
            )
        except discord.HTTPException:
            logger.exception("募集埋め込みの更新に失敗しました message_id=%s", room.message_id)
            return False
        return True

    async def _delayed_delete(self, channel_id: int, delay: float) -> None:
        try:
            await asyncio.sleep(max(0.0, delay))
            room = self._rooms.get(channel_id)
            if room is None:
                return
            channel = await self._resolve_voice_channel(channel_id)
            if channel is None:
                await self._delete_room(channel_id, reason="チャンネルが無い")
                return
            if count_human_members(channel.members) > 0:
                return
            reason = "空室" if room.occupied_once else "未入室"
            await self._delete_room(channel_id, reason=reason)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("空室削除に失敗しました channel_id=%s", channel_id)
        finally:
            self._grace_tasks.pop(channel_id, None)

    async def _delete_room(self, channel_id: int, reason: str) -> None:
        """VC を消し、募集埋め込みは終了表示のまま残す。"""
        async with self._lock:
            room = self._rooms.get(channel_id)
        self._cancel_grace(channel_id)
        self._cancel_recruit_count(channel_id)
        self._cancel_text_ttl(channel_id)
        self._active_names.pop(channel_id, None)
        await self._clear_owner_prompts(channel_id)
        channel = await self._resolve_voice_channel(channel_id)
        if channel is not None:
            await self._safe_delete_channel(channel, f"{BOT_DISPLAY_NAME} {reason}")
        if room is not None:
            await self._finalize_recruit(room, reason=reason)
        else:
            async with self._lock:
                self._rooms.pop(channel_id, None)
                save_rooms(self._rooms)
        logger.info("募集部屋を終了しました channel_id=%s reason=%s", channel_id, reason)

    async def _finalize_recruit(self, room: Room, *, reason: str) -> None:
        """埋め込みを募集終了にする。ボード更新に成功してから管理から外す。"""
        key = room.storage_key
        self._cancel_text_ttl(key)
        self._cancel_recruit_count(key)
        room.closed = True
        room.recruiting = False
        display = composed_room_name(room.kind_label, room.title)
        rewritten = False
        for attempt in range(1, 5):
            rewritten = await self._rewrite_recruit_embed(room, display, None)
            if rewritten:
                break
            logger.warning(
                "終了埋め込みの更新に失敗しました key=%s attempt=%s/4 reason=%s",
                key,
                attempt,
                reason,
            )
            await asyncio.sleep(1.0 * attempt)
        if rewritten and room.card_message_id:
            await self._delete_message(room.recruit_channel_id, room.card_message_id)
        async with self._lock:
            if rewritten:
                self._rooms.pop(key, None)
            else:
                # ボード更新できるまで残し、監視ループで再試行する
                self._rooms[key] = room
            save_rooms(self._rooms)
        if rewritten:
            logger.info(
                "募集を終了表示にしました key=%s message_id=%s reason=%s",
                key,
                room.message_id,
                reason,
            )
        else:
            logger.error(
                "ボード更新に失敗したので管理に残す key=%s message_id=%s reason=%s",
                key,
                room.message_id,
                reason,
            )

    async def _delete_message(self, channel_id: int, message_id: int) -> None:
        channel = await self._resolve_text_channel(channel_id)
        if channel is None or not message_id:
            return
        try:
            message = await channel.fetch_message(message_id)
            await message.delete()
        except discord.NotFound:
            return
        except discord.HTTPException:
            logger.exception("メッセージ削除に失敗しました message_id=%s", message_id)

    def _schedule_text_ttl(self, key: int) -> None:
        self._cancel_text_ttl(key)
        if TEXT_RECRUIT_TTL_SECONDS <= 0:
            return
        room = self._rooms.get(key)
        if room is None or not room.text_only or room.closed:
            return
        elapsed = time.time() - room.created_at if room.created_at else 0.0
        delay = max(0.0, TEXT_RECRUIT_TTL_SECONDS - elapsed)
        logger.info("募集のみ TTL を予約 key=%s delay=%.1fs", key, delay)
        # Bot のループに明示的に載せる（取りこぼし防止。監視ループが本命）
        self._ttl_tasks[key] = self.bot.loop.create_task(
            self._text_ttl_expire(key, delay),
            name=f"vc-text-ttl-{key}",
        )

    def _cancel_text_ttl(self, key: int) -> None:
        task = self._ttl_tasks.pop(key, None)
        if task is not None and not task.done():
            task.cancel()

    async def _text_ttl_expire(self, key: int, delay: float) -> None:
        try:
            if delay > 0:
                await asyncio.sleep(delay)
            await self._finalize_text_if_overdue(key, reason="TTL自動終了")
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("募集のみ TTL 終了に失敗しました key=%s", key)
        finally:
            if self._ttl_tasks.get(key) is asyncio.current_task():
                self._ttl_tasks.pop(key, None)

    async def _finalize_text_if_overdue(self, key: int, *, reason: str) -> bool:
        """期限超過の募集のみを終了する。終了したら True。"""
        if TEXT_RECRUIT_TTL_SECONDS <= 0:
            return False
        room = self._rooms.get(key)
        if room is None or room.closed or not room.text_only:
            return False
        elapsed = time.time() - room.created_at if room.created_at else TEXT_RECRUIT_TTL_SECONDS
        if elapsed < TEXT_RECRUIT_TTL_SECONDS:
            return False
        await self._finalize_recruit(room, reason=reason)
        return True

    @tasks.loop(seconds=10)
    async def _text_ttl_watch(self) -> None:
        """期限超過の終了と、終了表示の取りこぼし再試行。"""
        for key, room in list(self._rooms.items()):
            if not room.text_only:
                continue
            try:
                if room.closed:
                    display = composed_room_name(room.kind_label, room.title)
                    if await self._rewrite_recruit_embed(room, display, None):
                        if room.card_message_id:
                            await self._delete_message(
                                room.recruit_channel_id, room.card_message_id
                            )
                        async with self._lock:
                            self._rooms.pop(key, None)
                            save_rooms(self._rooms)
                        logger.info(
                            "募集を終了表示にしました key=%s message_id=%s reason=終了表示再試行",
                            key,
                            room.message_id,
                        )
                    continue
                if TEXT_RECRUIT_TTL_SECONDS <= 0:
                    continue
                await self._finalize_text_if_overdue(key, reason="TTL監視終了")
            except Exception:
                logger.exception("募集のみ TTL 監視に失敗しました key=%s", key)

    @_text_ttl_watch.before_loop
    async def _before_text_ttl_watch(self) -> None:
        await self.bot.wait_until_ready()
        logger.info(
            "募集のみ TTL 監視を開始しました interval=10s ttl=%ss",
            TEXT_RECRUIT_TTL_SECONDS,
        )

    @tasks.loop(seconds=15)
    async def _voice_empty_watch(self) -> None:
        """人間0人の VC 付き部屋で空室タイマー取りこぼしを拾う（Botのみ残留含む）。"""
        for channel_id, room in list(self._rooms.items()):
            if room.text_only or room.closed:
                continue
            try:
                if channel_id in self._grace_tasks:
                    continue
                channel = await self._resolve_voice_channel(channel_id)
                if channel is None:
                    await self._delete_room(channel_id, reason="チャンネルが無い")
                    continue
                if count_human_members(channel.members) > 0:
                    continue
                await self._on_managed_leave(channel_id)
            except Exception:
                logger.exception("VC空室監視に失敗しました channel_id=%s", channel_id)

    @_voice_empty_watch.before_loop
    async def _before_voice_empty_watch(self) -> None:
        await self.bot.wait_until_ready()
        logger.info("VC空室監視を開始しました interval=15s（人間0人＝Botのみも空室）")

    async def _reconcile_rooms(self) -> None:
        """再起動後、残っている部屋と埋め込みを実際の VC／TTL に合わせる。"""
        for channel_id, room in list(self._rooms.items()):
            try:
                if room.closed:
                    async with self._lock:
                        self._rooms.pop(channel_id, None)
                        save_rooms(self._rooms)
                    continue
                if room.text_only:
                    if TEXT_RECRUIT_TTL_SECONDS > 0:
                        done = await self._finalize_text_if_overdue(
                            channel_id, reason="再起動時TTL超過"
                        )
                        if not done:
                            self._schedule_text_ttl(channel_id)
                    continue
                channel = await self._resolve_voice_channel(channel_id)
                if channel is None:
                    await self._delete_room(channel_id, reason="再起動時に VC が無かった")
                    continue
                self._active_names[channel_id] = channel.name
                if count_human_members(channel.members) > 0:
                    if not room.occupied_once:
                        room.occupied_once = True
                        save_rooms(self._rooms)
                    self._schedule_recruit_count(channel_id)
                    continue
                if room.occupied_once:
                    self._schedule_occupied_empty(channel_id)
                    continue
                remaining = vacant_remaining_seconds(room.created_at)
                if remaining <= 0:
                    await self._delete_room(channel_id, reason="未入室")
                    continue
                self._schedule_vacant(channel_id)
            except Exception:
                logger.exception("部屋の再同期に失敗しました channel_id=%s", channel_id)

    async def _abandon_channel(self, channel: discord.VoiceChannel, reason: str) -> None:
        self._active_names.pop(channel.id, None)
        await self._safe_delete_channel(channel, reason)

    async def _safe_delete_channel(self, channel: discord.VoiceChannel, reason: str) -> None:
        # Botが残っていてもチャンネルごと消す（切断失敗は無視）
        for member in list(channel.members):
            if not member.bot:
                continue
            try:
                await member.move_to(None, reason=reason)
            except discord.HTTPException:
                logger.debug(
                    "VC削除前のBot切断をスキップしました channel_id=%s user_id=%s",
                    channel.id,
                    member.id,
                )
        try:
            await channel.delete(reason=reason)
        except discord.NotFound:
            return
        except discord.HTTPException:
            logger.exception("部屋 VC の削除に失敗しました channel_id=%s", channel.id)

    async def _resolve_category(self) -> discord.CategoryChannel | None:
        channel = await self._resolve_channel(CREATE_CATEGORY_ID)
        if isinstance(channel, discord.CategoryChannel):
            return channel
        return None

    async def _resolve_voice_channel(self, channel_id: int) -> discord.VoiceChannel | None:
        channel = await self._resolve_channel(channel_id)
        if isinstance(channel, discord.VoiceChannel):
            return channel
        return None

    async def _resolve_text_channel(self, channel_id: int) -> discord.TextChannel | None:
        channel = await self._resolve_channel(channel_id)
        if isinstance(channel, discord.TextChannel):
            return channel
        return None

    async def _resolve_channel(
        self, channel_id: int
    ) -> discord.abc.GuildChannel | discord.Thread | None:
        if channel_id == 0:
            return None
        channel = self.bot.get_channel(channel_id)
        if isinstance(channel, (discord.abc.GuildChannel, discord.Thread)):
            return channel
        try:
            fetched = await self.bot.fetch_channel(channel_id)
        except discord.HTTPException:
            return None
        if isinstance(fetched, (discord.abc.GuildChannel, discord.Thread)):
            return fetched
        return None

    def _remember_owner_prompt(self, channel_id: int, interaction: discord.Interaction) -> None:
        prompts = self._owner_prompts.setdefault(channel_id, [])
        if interaction not in prompts:
            prompts.append(interaction)

    async def _clear_owner_prompts(self, channel_id: int) -> None:
        prompts = self._owner_prompts.pop(channel_id, [])
        for interaction in prompts:
            await delete_ephemeral(interaction)

    def _cooldown_remaining(self, user_id: int) -> int:
        last = self._cooldowns.get(user_id)
        if last is None:
            return 0
        elapsed = datetime.now(timezone.utc) - last
        remain = timedelta(seconds=CREATE_COOLDOWN_SECONDS) - elapsed
        return max(0, int(remain.total_seconds()))


def _is_ephemeral_message(interaction: discord.Interaction) -> bool:
    message = interaction.message
    return message is not None and message.flags.ephemeral


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(RecruitCog(bot))
