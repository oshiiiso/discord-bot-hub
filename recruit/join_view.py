"""募集埋め込みの参加ボタン。再起動後も custom_id から復元する。"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, cast

import discord

from logging_config import get_logger
from replies import defer_ephemeral, send_ephemeral
from recruit import messages as msg

if TYPE_CHECKING:
    from cogs.recruit import RecruitCog

logger = get_logger(__name__)


class VcJoinButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"vc:join:(?P<channel_id>[0-9]+)",
):
    """緑の参加ボタン。リンクボタンは Discord が灰色固定なので使わない。"""

    def __init__(self, channel_id: int) -> None:
        super().__init__(
            discord.ui.Button(
                label=msg.MSG_JOIN_BUTTON,
                style=discord.ButtonStyle.success,
                emoji=msg.MSG_JOIN_BUTTON_EMOJI,
                custom_id=f"vc:join:{channel_id}",
            )
        )
        self.channel_id = channel_id

    @classmethod
    async def from_custom_id(
        cls,
        interaction: discord.Interaction,
        item: discord.ui.Button,
        match: re.Match[str],
        /,
    ) -> VcJoinButton:
        return cls(int(match["channel_id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        try:
            cog = interaction.client.get_cog("RecruitCog")
            if cog is None:
                await send_ephemeral(interaction, msg.MSG_ROOM_GONE)
                return
            await cast("RecruitCog", cog).join_managed_room(interaction, self.channel_id)
        except Exception:
            logger.exception("参加ボタンの処理に失敗しました channel_id=%s", self.channel_id)
            await send_ephemeral(interaction, msg.MSG_INVITE_FAILED)


class VcTextJoinButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"vc:tjoin:(?P<message_id>[0-9]+)",
):
    """募集のみの参加／取消トグル。作成者以外が使える。"""

    def __init__(self, message_id: int) -> None:
        super().__init__(
            discord.ui.Button(
                label=msg.MSG_TEXT_JOIN_BUTTON,
                style=discord.ButtonStyle.success,
                emoji=msg.MSG_TEXT_JOIN_BUTTON_EMOJI,
                custom_id=f"vc:tjoin:{message_id}",
            )
        )
        self.message_id = message_id

    @classmethod
    async def from_custom_id(
        cls,
        interaction: discord.Interaction,
        item: discord.ui.Button,
        match: re.Match[str],
        /,
    ) -> VcTextJoinButton:
        return cls(int(match["message_id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await defer_ephemeral(interaction):
            return
        try:
            cog = interaction.client.get_cog("RecruitCog")
            if cog is None:
                await send_ephemeral(interaction, msg.MSG_ROOM_GONE, persist=True)
                return
            await cast("RecruitCog", cog).toggle_text_join(interaction, self.message_id)
        except Exception:
            logger.exception("募集のみ参加の処理に失敗しました message_id=%s", self.message_id)
            await send_ephemeral(interaction, msg.MSG_TEXT_JOIN_FAILED, persist=True)
