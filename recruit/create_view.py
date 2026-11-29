"""部屋作成ボタン・ゲーム／形式選択・設定モーダル。再起動後も custom_id から復元する。"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, cast

import discord

from logging_config import get_logger
from replies import defer_component_ephemeral, defer_ephemeral, edit_original, send_ephemeral
from recruit import messages as msg
from recruit.config import (
    CREATE_COOLDOWN_SECONDS,
    DEFAULT_TEXT_CAPACITY,
    EMPTY_GRACE_SECONDS,
    ROOM_DETAILS_MAX,
    ROOM_TITLE_MAX,
    UNLIMITED_OCCUPANCY,
    VACANT_TIMEOUT_SECONDS,
)
from recruit.board import (
    MODE_TEXT,
    MODE_VOICE,
    GameChoice,
    choices_for_member,
    label_for_game_key,
    select_options,
)
from recruit.rooms import clip_plain, parse_occupancy

if TYPE_CHECKING:
    from cogs.recruit import RecruitCog

logger = get_logger(__name__)
CREATE_BUTTON_CUSTOM_ID = "vc:create"


class VcCreateButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"vc:create",
):
    """パネルからゲーム選択を開く。"""

    def __init__(self) -> None:
        super().__init__(
            discord.ui.Button(
                label=msg.MSG_CREATE_BUTTON,
                style=discord.ButtonStyle.success,
                emoji=msg.MSG_CREATE_BUTTON_EMOJI,
                custom_id=CREATE_BUTTON_CUSTOM_ID,
            )
        )

    @classmethod
    async def from_custom_id(
        cls,
        interaction: discord.Interaction,
        item: discord.ui.Button,
        match: re.Match[str],
        /,
    ) -> VcCreateButton:
        return cls()

    async def callback(self, interaction: discord.Interaction) -> None:
        # 先に ack（3秒切れ＝10062 を防ぐ）。中身はあとで edit
        if not await defer_component_ephemeral(interaction):
            return
        try:
            cog = _vc_cog(interaction)
            if cog is None:
                await edit_original(interaction, content=msg.MSG_CREATE_FAILED, persist=True)
                return
            member = cog.resolve_member(interaction)
            if member is None:
                await edit_original(interaction, content=msg.MSG_CREATE_FAILED, persist=True)
                return
            choices = choices_for_member(member)
            guild = member.guild if isinstance(member.guild, discord.Guild) else None
            if not await _edit_game_pick(interaction, choices, guild):
                # 絵文字付きが落ちたら絵文字なしで再試行
                if not await _edit_game_pick(interaction, choices, None):
                    await edit_original(
                        interaction,
                        content=msg.MSG_CREATE_FAILED,
                        persist=True,
                    )
        except Exception:
            logger.exception("部屋作成ボタンの処理に失敗しました")
            await edit_original(interaction, content=msg.MSG_CREATE_FAILED, persist=True)


async def _edit_game_pick(
    interaction: discord.Interaction,
    choices: list[GameChoice],
    guild: discord.Guild | None,
) -> bool:
    return await edit_original(
        interaction,
        content=msg.MSG_PICK_GAME,
        view=GamePickView(choices, guild=guild),
        persist=True,
    )


class GamePickView(discord.ui.View):
    """ephemeral のゲーム Select。"""

    def __init__(
        self,
        choices: list[GameChoice],
        *,
        guild: discord.Guild | None = None,
    ) -> None:
        super().__init__(timeout=300)
        self.add_item(_GameSelect(choices, guild=guild))


class _GameSelect(discord.ui.Select):
    def __init__(
        self,
        choices: list[GameChoice],
        *,
        guild: discord.Guild | None = None,
    ) -> None:
        self._labels = {c.key: c.label for c in choices}
        # ephemeral の付け替え用 Select は毎回ユニーク ID（固定 ID だと衝突して無応答になる）
        super().__init__(
            placeholder=msg.MSG_PICK_GAME_PLACEHOLDER,
            min_values=1,
            max_values=1,
            options=select_options(choices, guild),
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        key = self.values[0] if self.values else ""
        label = self._labels.get(key) or label_for_game_key(key)
        if not key or label is None:
            await send_ephemeral(interaction, msg.MSG_GAME_INVALID, persist=True)
            return
        # 同一メッセージ更新は edit_message 一発で ack（3秒以内）
        try:
            await interaction.response.edit_message(
                content=msg.MSG_PICK_MODE,
                view=ModePickView(game_key=key, game_label=label),
            )
        except discord.HTTPException as exc:
            logger.warning(
                "形式選択の表示に失敗しました status=%s code=%s text=%s",
                exc.status,
                exc.code,
                exc.text,
            )
            if not interaction.response.is_done():
                await send_ephemeral(interaction, msg.MSG_CREATE_FAILED, persist=True)


class ModePickView(discord.ui.View):
    """VC 付き／募集のみ。"""

    def __init__(self, *, game_key: str, game_label: str) -> None:
        super().__init__(timeout=300)
        self.add_item(_ModeSelect(game_key=game_key, game_label=game_label))


class _ModeSelect(discord.ui.Select):
    def __init__(self, *, game_key: str, game_label: str) -> None:
        self.game_key = game_key
        self.game_label = game_label
        super().__init__(
            placeholder=msg.MSG_PICK_MODE_PLACEHOLDER,
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(
                    label=msg.MSG_MODE_VOICE,
                    value=MODE_VOICE,
                    description=msg.MSG_MODE_VOICE_DESC,
                    emoji="🔊",
                ),
                discord.SelectOption(
                    label=msg.MSG_MODE_TEXT,
                    value=MODE_TEXT,
                    description=msg.MSG_MODE_TEXT_DESC,
                    emoji="📝",
                ),
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        mode = self.values[0] if self.values else ""
        if mode not in (MODE_VOICE, MODE_TEXT):
            await send_ephemeral(interaction, msg.MSG_MODE_INVALID, persist=True)
            return
        # Modal は初回応答で出す（defer 不可）。出し方 ephemeral は cog 側で後から消す
        cog = _vc_cog(interaction)
        if cog is not None:
            cog.remember_mode_pick(interaction.user.id, interaction)
        try:
            await interaction.response.send_modal(
                CreateRoomModal(
                    game_key=self.game_key,
                    game_label=self.game_label,
                    mode=mode,
                )
            )
        except discord.HTTPException as exc:
            logger.warning(
                "部屋作成モーダルの表示に失敗しました status=%s code=%s text=%s",
                exc.status,
                exc.code,
                exc.text,
            )
            if not interaction.response.is_done():
                await send_ephemeral(interaction, msg.MSG_CREATE_FAILED, persist=True)


class CreateRoomModal(discord.ui.Modal):
    """部屋名・詳細・人数。形式で項目が違う。ゲームと形式は先に選ぶ。"""

    def __init__(self, *, game_key: str, game_label: str, mode: str) -> None:
        title = msg.MSG_MODAL_TITLE_TEXT if mode == MODE_TEXT else msg.MSG_MODAL_TITLE
        super().__init__(title=title, timeout=300)
        self.game_key = game_key
        self.game_label = game_label
        self.mode = mode
        self.name_input = discord.ui.TextInput(
            required=False,
            max_length=ROOM_TITLE_MAX,
            placeholder=msg.MSG_MODAL_NAME_PLACEHOLDER,
        )
        self.details_input = discord.ui.TextInput(
            style=discord.TextStyle.paragraph,
            required=False,
            max_length=ROOM_DETAILS_MAX,
            placeholder=msg.MSG_MODAL_DETAILS_PLACEHOLDER,
        )
        self.add_item(
            discord.ui.Label(
                text=msg.MSG_MODAL_NAME,
                description=msg.MSG_MODAL_NAME_DESC,
                component=self.name_input,
            )
        )
        self.add_item(
            discord.ui.Label(
                text=msg.MSG_MODAL_DETAILS,
                description=msg.MSG_MODAL_DETAILS_DESC,
                component=self.details_input,
            )
        )
        self.unlimited_checkbox: discord.ui.Checkbox | None = None
        self.occupancy_input: discord.ui.TextInput | None = None
        if mode == MODE_TEXT:
            self.occupancy_input = discord.ui.TextInput(
                required=False,
                max_length=2,
                placeholder=msg.MSG_MODAL_CAPACITY_PLACEHOLDER,
            )
            self.add_item(
                discord.ui.Label(
                    text=msg.MSG_MODAL_CAPACITY,
                    description=msg.MSG_MODAL_CAPACITY_DESC,
                    component=self.occupancy_input,
                )
            )
            return
        self.unlimited_checkbox = discord.ui.Checkbox(default=True)
        self.occupancy_input = discord.ui.TextInput(
            required=False,
            max_length=2,
            placeholder=msg.MSG_MODAL_OCCUPANCY_PLACEHOLDER,
        )
        self.add_item(
            discord.ui.Label(
                text=msg.MSG_MODAL_UNLIMITED,
                description=msg.MSG_MODAL_UNLIMITED_DESC,
                component=self.unlimited_checkbox,
            )
        )
        self.add_item(
            discord.ui.Label(
                text=msg.MSG_MODAL_OCCUPANCY,
                description=msg.MSG_MODAL_OCCUPANCY_DESC,
                component=self.occupancy_input,
            )
        )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        # 部屋作成は API 待ちになるので先に ack（complete 側では再 defer しない）
        if not await defer_ephemeral(interaction):
            return
        cog = _vc_cog(interaction)
        if cog is None:
            await send_ephemeral(interaction, msg.MSG_CREATE_FAILED, persist=True)
            return
        if self.mode == MODE_TEXT:
            raw_cap = str(self.occupancy_input.value or "").strip() if self.occupancy_input else ""
            if not raw_cap:
                occupancy = DEFAULT_TEXT_CAPACITY
            else:
                occupancy = parse_occupancy(raw_cap)
                if occupancy is None:
                    await send_ephemeral(interaction, msg.MSG_CAPACITY_INVALID, persist=True)
                    return
        elif self.unlimited_checkbox is not None and self.unlimited_checkbox.value:
            occupancy = UNLIMITED_OCCUPANCY
        else:
            occupancy = parse_occupancy(
                str(self.occupancy_input.value or "") if self.occupancy_input else ""
            )
            if occupancy is None:
                await send_ephemeral(interaction, msg.MSG_OCCUPANCY_INVALID, persist=True)
                return
        title = clip_plain(str(self.name_input.value or ""), ROOM_TITLE_MAX)
        details = clip_plain(str(self.details_input.value or ""), ROOM_DETAILS_MAX, keep_newlines=True)
        await cog.complete_create_room(
            interaction,
            game_key=self.game_key,
            kind_label=self.game_label,
            mode=self.mode,
            title=title,
            details=details,
            occupancy=occupancy,
            already_deferred=True,
        )

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        logger.exception("部屋作成モーダルの処理に失敗しました")
        await send_ephemeral(interaction, msg.MSG_CREATE_FAILED, persist=True)


def create_room_view() -> discord.ui.View:
    """パネルに載せる作成ボタン。"""
    view = discord.ui.View(timeout=None)
    view.add_item(VcCreateButton())
    return view


def _labeled_block(label: str, value: str) -> str:
    """項目名は太字、値は通常。項目同士は空行で区切る。"""
    return f"**{label}**\n{value}"


def format_capacity(occupied: int, occupancy: int) -> str:
    """募集埋め込み用の人数表示。0 以下は無制限。"""
    if occupancy <= UNLIMITED_OCCUPANCY:
        return f"{occupied}/{msg.MSG_OCCUPANCY_UNLIMITED}"
    return f"{occupied}/{occupancy}"


def format_member_mentions(user_ids: list[int]) -> str:
    """参加メンバーのメンション一覧。"""
    if not user_ids:
        return "—"
    return " ".join(f"<@{uid}>" for uid in user_ids)


def recruit_embed(
    *,
    name: str,
    mention: str,
    details: str,
    kind_label: str,
    occupied: int,
    occupancy: int,
    room_mention: str,
    recruiting: bool = True,
    ended: bool = False,
    auto_end_label: str | None = None,
    member_ids: list[int] | None = None,
) -> discord.Embed:
    """募集チャンネルに出す埋め込み。終了／停止中や募集のみは参加リンクを出さない。"""
    blocks = [msg.MSG_EMBED_DESCRIPTION.format(mention=mention)]
    if details:
        blocks.append(details)
    if ended:
        status = msg.MSG_EMBED_STATUS_ENDED
        color = msg.MSG_EMBED_COLOR_ENDED
    elif recruiting:
        status = msg.MSG_EMBED_STATUS_OPEN
        color = msg.MSG_EMBED_COLOR_OPEN
    else:
        status = msg.MSG_EMBED_STATUS_CLOSED
        color = msg.MSG_EMBED_COLOR_CLOSED
    items = [
        _labeled_block(msg.MSG_EMBED_STATUS, status),
        _labeled_block(msg.MSG_EMBED_KIND, kind_label),
        _labeled_block(msg.MSG_EMBED_CAPACITY, format_capacity(occupied, occupancy)),
    ]
    if member_ids is not None:
        items.append(_labeled_block(msg.MSG_EMBED_MEMBERS, format_member_mentions(member_ids)))
    if auto_end_label and not ended:
        items.append(_labeled_block(msg.MSG_EMBED_AUTO_END, auto_end_label))
    if recruiting and not ended and room_mention:
        items.append(_labeled_block(msg.MSG_EMBED_ROOM, room_mention))
    blocks.append("\n\n".join(items))
    return discord.Embed(title=name, description="\n\n".join(blocks), color=color)


def recruit_embed_for_room(
    room: object,
    *,
    channel_name: str,
    occupied: int,
    room_mention: str,
    auto_end_label: str | None = None,
) -> discord.Embed | None:
    """保存済みメタから募集埋め込みを組み立てる。メタ無しの古い部屋は None。"""
    from recruit.rooms import Room

    if not isinstance(room, Room) or not room.kind_label:
        return None
    mention_room = "" if room.text_only or room.closed else room_mention
    member_ids = room.participants if room.text_only else None
    occupied_count = len(member_ids) if member_ids is not None else occupied
    kind = room.kind_label or "—"
    if int(getattr(room, "role_id", 0) or 0):
        kind = f"{kind}\n<@&{int(room.role_id)}>"
    return recruit_embed(
        name=channel_name,
        mention=f"<@{room.owner_id}>",
        details=room.details,
        kind_label=kind,
        occupied=occupied_count,
        occupancy=room.occupancy,
        room_mention=mention_room,
        recruiting=room.recruiting and not room.closed,
        ended=room.closed,
        auto_end_label=None if room.closed else auto_end_label,
        member_ids=member_ids,
    )


_OCCUPANCY_IN_DESC = re.compile(
    rf"(\*\*(?:👥 )?人数\*\*|(?:👥 )?人数)\n(\d+)/(\d+|{re.escape(msg.MSG_OCCUPANCY_UNLIMITED)})"
)


def apply_occupied_count(embed: discord.Embed, occupied: int) -> bool:
    """募集埋め込みの現在人数を合わせる。変わったら True。"""
    changed = False
    description = embed.description or ""
    replaced, count = _OCCUPANCY_IN_DESC.subn(
        lambda m: f"{m.group(1)}\n{occupied}/{m.group(3)}",
        description,
        count=1,
    )
    if count and replaced != description:
        embed.description = replaced
        changed = True
    for i, field in enumerate(embed.fields):
        name = field.name or ""
        if name != msg.MSG_EMBED_CAPACITY and not name.endswith("人数"):
            continue
        value = field.value or ""
        if "/" not in value:
            break
        max_part = value.rsplit("/", 1)[-1].strip()
        if not max_part.isdigit() and max_part != msg.MSG_OCCUPANCY_UNLIMITED:
            break
        new_val = f"{occupied}/{max_part}"
        if new_val != value:
            embed.set_field_at(i, name=name, value=new_val, inline=field.inline)
            changed = True
        break
    return changed


def format_duration_ja(seconds: int) -> str:
    """待ち時間表示。時間／分／秒。"""
    if seconds <= 0:
        return "すぐ"
    if seconds % 3600 == 0:
        return f"{seconds // 3600}時間"
    if seconds % 60 == 0:
        return f"{seconds // 60}分"
    return f"{seconds}秒"


def format_auto_end_when(end_at: float, *, tz_name: str = "Asia/Tokyo") -> str:
    """自動終了時刻を M/d HH:mm（ローカルTZ）で返す。"""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        from datetime import timedelta, timezone

        tz = timezone(timedelta(hours=9), name="JST")
    when = datetime.fromtimestamp(end_at, tz=tz)
    return f"{when.month}/{when.day} {when.hour:02d}:{when.minute:02d}"


def panel_embed() -> discord.Embed:
    note = msg.MSG_PANEL_NOTE.format(
        vacant=format_duration_ja(VACANT_TIMEOUT_SECONDS),
        empty=format_duration_ja(EMPTY_GRACE_SECONDS),
        cooldown=format_duration_ja(CREATE_COOLDOWN_SECONDS),
    )
    description = "\n\n".join(
        [
            msg.MSG_PANEL_DESCRIPTION,
            _labeled_block(msg.MSG_PANEL_FIELD_HOW, msg.MSG_PANEL_HOW),
            _labeled_block(msg.MSG_PANEL_FIELD_NOTE, note),
            _labeled_block(msg.MSG_PANEL_FIELD_EXAMPLE, msg.MSG_PANEL_FOOTER),
        ]
    )
    return discord.Embed(
        title=msg.MSG_PANEL_TITLE,
        description=description,
        color=0x5865F2,
    )


def is_panel_message(message: discord.Message, bot_id: int) -> bool:
    if message.author.id != bot_id:
        return False
    for row in message.components:
        children = getattr(row, "children", None) or []
        for child in children:
            if getattr(child, "custom_id", None) == CREATE_BUTTON_CUSTOM_ID:
                return True
    return False


def _vc_cog(interaction: discord.Interaction) -> RecruitCog | None:
    cog = interaction.client.get_cog("RecruitCog")
    if cog is None:
        return None
    return cast("RecruitCog", cog)
