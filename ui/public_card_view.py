"""公開カード投稿（Components V2）。文言→画像→文言→ボタン。"""

from __future__ import annotations

import re

import discord

import messages as msg
from logging_config import get_logger
from replies import send_ephemeral
from services import flex_share
from services.copy import t
from ui.start_view import _StartButton

logger = get_logger(__name__)

_CARD_FILENAME = "build.png"


class PublicCardView(discord.ui.LayoutView):
    """生成CHのカード投稿。ショップ同様に Text / Media / Text / ボタン。"""

    def __init__(
        self,
        owner_id: int,
        *,
        poster: str,
        nickname: str,
        character: str,
        filename: str = _CARD_FILENAME,
    ) -> None:
        super().__init__(timeout=None)
        header = t(
            msg.MSG_CARD_PUBLIC_HEADER,
            poster=poster,
            nickname=nickname,
            character=character,
        )
        self.add_item(discord.ui.TextDisplay(header))
        self.add_item(
            discord.ui.MediaGallery(
                discord.MediaGalleryItem(f"attachment://{filename}"),
            )
        )
        self.add_item(discord.ui.TextDisplay(t(msg.MSG_02)))
        # Start は固定 custom_id（StartCardView で永続）。共有は DynamicItem
        self.add_item(
            discord.ui.ActionRow(
                _StartButton(),
                discord.ui.Button(
                    label=t(msg.MSG_FLEX_SHARE)[:80],
                    style=discord.ButtonStyle.secondary,
                    emoji=msg.MSG_FLEX_SHARE_EMOJI,
                    custom_id=f"buildcard:flex:{owner_id}",
                ),
            )
        )


class FlexShareButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"buildcard:flex:(?P<owner_id>[0-9]+)",
):
    """再起動後も custom_id から復元して自慢共有を処理する。"""

    def __init__(self, owner_id: int) -> None:
        super().__init__(
            discord.ui.Button(
                label=t(msg.MSG_FLEX_SHARE)[:80],
                style=discord.ButtonStyle.secondary,
                emoji=msg.MSG_FLEX_SHARE_EMOJI,
                custom_id=f"buildcard:flex:{owner_id}",
            )
        )
        self.owner_id = owner_id

    @classmethod
    async def from_custom_id(
        cls,
        interaction: discord.Interaction,
        item: discord.ui.Button,
        match: re.Match[str],
        /,
    ) -> FlexShareButton:
        return cls(int(match["owner_id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        try:
            if interaction.user.id != self.owner_id:
                await send_ephemeral(interaction, t(msg.MSG_FLEX_SHARE_FORBIDDEN))
                return
            if interaction.message is None:
                await send_ephemeral(interaction, t(msg.ERR_03))
                return
            wait = flex_share.cooldown_wait(
                user_id=interaction.user.id,
                card_message_id=interaction.message.id,
            )
            if wait.blocked:
                parts: list[str] = []
                if wait.card_left > 0:
                    parts.append(
                        t(msg.MSG_FLEX_SHARE_CD_CARD, seconds=max(1, int(wait.card_left + 0.999)))
                    )
                if wait.user_left > 0:
                    parts.append(
                        t(msg.MSG_FLEX_SHARE_CD_USER, seconds=max(1, int(wait.user_left + 0.999)))
                    )
                await send_ephemeral(interaction, "\n".join(parts))
                return
            await interaction.response.send_modal(
                FlexShareModal(
                    owner_id=self.owner_id,
                    source_channel_id=interaction.channel_id or 0,
                    source_message_id=interaction.message.id,
                )
            )
        except discord.HTTPException:
            logger.warning("自慢共有ボタンの応答に失敗しました")
        except Exception:
            logger.exception("自慢共有ボタンの処理に失敗しました code=BC-FLEX-02")
            await send_ephemeral(interaction, t(msg.MSG_ERR_GENERIC_CODE, code="BC-FLEX-02"))


class FlexShareModal(discord.ui.Modal):
    def __init__(
        self,
        *,
        owner_id: int,
        source_channel_id: int,
        source_message_id: int,
    ) -> None:
        super().__init__(title=t(msg.MSG_FLEX_SHARE_MODAL_TITLE)[:45])
        self.owner_id = owner_id
        self.source_channel_id = source_channel_id
        self.source_message_id = source_message_id
        self.comment = discord.ui.TextInput(
            label=t(msg.MSG_FLEX_SHARE_MODAL_LABEL)[:45],
            placeholder=t(msg.MSG_FLEX_SHARE_MODAL_PLACEHOLDER),
            style=discord.TextStyle.paragraph,
            min_length=1,
            max_length=500,
            required=True,
        )
        self.add_item(self.comment)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.owner_id:
            await send_ephemeral(interaction, t(msg.MSG_FLEX_SHARE_FORBIDDEN))
            return
        wait = flex_share.cooldown_wait(
            user_id=interaction.user.id,
            card_message_id=self.source_message_id,
        )
        if wait.blocked:
            await send_ephemeral(
                interaction,
                t(msg.MSG_FLEX_SHARE_CD_USER, seconds=max(1, int(wait.max_left + 0.999))),
            )
            return

        # modal_submit も thinking=True がないと ephemeral にならない
        await interaction.response.defer(ephemeral=True, thinking=True)
        source = await _fetch_source(interaction, self.source_channel_id, self.source_message_id)
        if source is None:
            await send_ephemeral(interaction, t(msg.MSG_FLEX_SHARE_NO_CARD), persist=True)
            return

        status, _sent = await flex_share.post_flex_share(
            interaction.client,
            user=interaction.user,
            source_message=source,
            comment=str(self.comment.value or ""),
        )
        if status == "ok":
            await send_ephemeral(interaction, t(msg.MSG_FLEX_SHARE_OK))
            return
        if status == "no_channel":
            await send_ephemeral(interaction, t(msg.MSG_FLEX_SHARE_NO_CH), persist=True)
            return
        if status == "no_image":
            await send_ephemeral(interaction, t(msg.MSG_FLEX_SHARE_NO_CARD), persist=True)
            return
        if status == "no_perms":
            await send_ephemeral(
                interaction,
                t(msg.MSG_ERR_GENERIC_CODE, code="BC-FLEX-PERM-01"),
                persist=True,
            )
            return
        await send_ephemeral(
            interaction,
            t(msg.MSG_ERR_GENERIC_CODE, code="BC-FLEX-01"),
            persist=True,
        )

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        logger.exception("自慢共有 Modal に失敗しました code=BC-FLEX-03")
        await send_ephemeral(interaction, t(msg.MSG_ERR_GENERIC_CODE, code="BC-FLEX-03"))


async def _fetch_source(
    interaction: discord.Interaction,
    channel_id: int,
    message_id: int,
) -> discord.Message | None:
    channel = interaction.client.get_channel(channel_id)
    if channel is None:
        try:
            channel = await interaction.client.fetch_channel(channel_id)
        except discord.HTTPException:
            return None
    if not isinstance(channel, (discord.TextChannel, discord.Thread)):
        return None
    try:
        return await channel.fetch_message(message_id)
    except discord.HTTPException:
        return None
