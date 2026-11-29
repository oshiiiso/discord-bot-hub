"""ビルドカードのスクショ・成果CH共有（クールダウン・投稿・fanpoint 帰属）。"""

from __future__ import annotations

import io
import time
from dataclasses import dataclass

import discord

import messages as msg
from config import (
    BUILDCARD_FLEX_SHARE_CARD_SECONDS,
    BUILDCARD_FLEX_SHARE_CHANNEL_ID,
    BUILDCARD_FLEX_SHARE_USER_SECONDS,
    CHANNEL_ID,
)
from logging_config import get_logger
from services.copy import t

logger = get_logger(__name__)

_card_until: dict[int, float] = {}
_user_until: dict[int, float] = {}
# Components V2 だと attachments が空のことがあるので、投稿時 PNG を控える
_card_png_by_message: dict[int, tuple[bytes, str]] = {}
_CARD_PNG_CACHE_MAX = 200


@dataclass(frozen=True)
class CooldownWait:
    card_left: float
    user_left: float

    @property
    def blocked(self) -> bool:
        return self.card_left > 0 or self.user_left > 0

    @property
    def max_left(self) -> float:
        return max(self.card_left, self.user_left)


def clear_cooldowns_for_tests() -> None:
    _card_until.clear()
    _user_until.clear()
    _card_png_by_message.clear()


def remember_card_png(message_id: int, raw: bytes, *, filename: str = "build.png") -> None:
    """自慢共有用に、公開投稿したカード PNG をメッセージ ID で控える。"""
    _card_png_by_message[int(message_id)] = (bytes(raw), filename or "build.png")
    overflow = len(_card_png_by_message) - _CARD_PNG_CACHE_MAX
    if overflow > 0:
        for key in list(_card_png_by_message.keys())[:overflow]:
            _card_png_by_message.pop(key, None)


def cooldown_wait(*, user_id: int, card_message_id: int) -> CooldownWait:
    now = time.monotonic()
    return CooldownWait(
        card_left=max(0.0, _card_until.get(card_message_id, 0.0) - now),
        user_left=max(0.0, _user_until.get(user_id, 0.0) - now),
    )


def arm_cooldown(*, user_id: int, card_message_id: int) -> None:
    now = time.monotonic()
    _card_until[card_message_id] = now + float(BUILDCARD_FLEX_SHARE_CARD_SECONDS)
    _user_until[user_id] = now + float(BUILDCARD_FLEX_SHARE_USER_SECONDS)


def _flex_channel_ids() -> list[int]:
    try:
        from fanpoint import config as fp_cfg
    except Exception:
        return []
    return [
        int(channel_id)
        for channel_id, kind in (fp_cfg.FANPOINT_CHANNEL_KINDS or {}).items()
        if kind == "flex"
    ]


async def resolve_flex_share_channel(
    bot: discord.Client,
    *,
    source_channel: discord.abc.GuildChannel | None = None,
) -> discord.TextChannel | None:
    """共有先: 明示 ID → 生成CHと同カテゴリの flex → なし。

    全体の自慢CH（FLEX 先頭）には落とさない。
    """
    preferred = int(BUILDCARD_FLEX_SHARE_CHANNEL_ID or 0)
    if preferred:
        channel = await _fetch_text_channel(bot, preferred)
        if channel is not None:
            return channel

    category_id: int | None = None
    if isinstance(source_channel, discord.abc.GuildChannel):
        category_id = source_channel.category_id
    if category_id is None and CHANNEL_ID:
        build_ch = await _fetch_text_channel(bot, int(CHANNEL_ID))
        if build_ch is not None:
            category_id = build_ch.category_id

    if category_id is None:
        return None

    for channel_id in _flex_channel_ids():
        channel = await _fetch_text_channel(bot, channel_id)
        if channel is None:
            continue
        if channel.category_id == category_id:
            return channel
    return None


async def _fetch_text_channel(
    bot: discord.Client,
    channel_id: int,
) -> discord.TextChannel | None:
    channel = bot.get_channel(channel_id)
    if channel is None:
        try:
            channel = await bot.fetch_channel(channel_id)
        except discord.HTTPException:
            return None
    return channel if isinstance(channel, discord.TextChannel) else None


def _iter_components(components: list[discord.Component] | None):
    for comp in components or []:
        yield comp
        children = getattr(comp, "children", None)
        if children:
            yield from _iter_components(list(children))


async def copy_first_image(message: discord.Message) -> discord.File | None:
    cached = _card_png_by_message.get(int(message.id))
    if cached is not None:
        raw, filename = cached
        return discord.File(fp=io.BytesIO(raw), filename=filename)

    for att in message.attachments:
        ctype = (att.content_type or "").lower()
        name = (att.filename or "").lower()
        if not (
            ctype.startswith("image/")
            or name.endswith((".png", ".jpg", ".jpeg", ".webp", ".gif"))
        ):
            continue
        try:
            raw = await att.read()
        except Exception:
            logger.warning("自慢共有: 添付の取得に失敗しました message=%s", message.id, exc_info=True)
            return None
        filename = att.filename or "build.png"
        return discord.File(fp=io.BytesIO(raw), filename=filename)

    # Components V2 MediaGallery（attachment が一覧に出ない場合）
    for comp in _iter_components(list(message.components)):
        if not isinstance(comp, discord.MediaGalleryComponent):
            continue
        for item in comp.items:
            media = item.media
            try:
                raw = await media.read()
            except Exception:
                logger.warning(
                    "自慢共有: MediaGallery の取得に失敗しました message=%s",
                    message.id,
                    exc_info=True,
                )
                continue
            filename = "build.png"
            url = (media.url or "").lower()
            for ext in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
                if ext in url:
                    filename = f"build{ext if ext != '.jpeg' else '.jpg'}"
                    break
            return discord.File(fp=io.BytesIO(raw), filename=filename)
    return None


def format_share_content(*, user: discord.abc.User, comment: str) -> str:
    text = (comment or "").strip()
    return t(msg.MSG_FLEX_SHARE_BODY, mention=user.mention, comment=text or "（なし）")


async def post_flex_share(
    bot: discord.Client,
    *,
    user: discord.abc.User,
    source_message: discord.Message,
    comment: str,
) -> tuple[str, discord.Message | None]:
    """戻り値: (status, sent|None)。

    status: ok / no_channel / no_image / no_perms / send_failed
    """
    source_channel = source_message.channel if isinstance(source_message.channel, discord.abc.GuildChannel) else None
    channel = await resolve_flex_share_channel(bot, source_channel=source_channel)
    if channel is None:
        return "no_channel", None

    from bot_perms import SEND_FILE, missing_channel_perm_labels

    if missing_channel_perm_labels(channel, *SEND_FILE):
        from bot_perms import log_missing_channel_perms

        log_missing_channel_perms(
            logger,
            channel,
            *SEND_FILE,
            code="BC-FLEX-PERM-01",
            context="自慢共有",
        )
        return "no_perms", None

    image = await copy_first_image(source_message)
    if image is None:
        return "no_image", None

    content = format_share_content(user=user, comment=comment)
    try:
        sent = await channel.send(
            content=content,
            file=image,
            allowed_mentions=discord.AllowedMentions(
                everyone=False, users=True, roles=False
            ),
        )
    except discord.HTTPException:
        logger.exception("自慢共有の投稿に失敗しました code=BC-FLEX-01 channel=%s", channel.id)
        return "send_failed", None

    arm_cooldown(user_id=user.id, card_message_id=source_message.id)
    await _apply_fanpoint(bot, sent, user.id)
    return "ok", sent


async def _apply_fanpoint(bot: discord.Client, message: discord.Message, user_id: int) -> None:
    try:
        from fanpoint import config as fp_cfg
        from fanpoint import points
        from fanpoint.storage import get_store
    except Exception:
        return
    if not fp_cfg.FANPOINT_ENABLED:
        return
    store = get_store()
    points.set_flex_attribution(store, message.id, user_id)
    gained = points.try_flex_post(store, user_id, message.id)
    if gained:
        logger.info("自慢共有加点 user=%s message=%s pts=%s", user_id, message.id, gained)
    cog = bot.get_cog("FanpointCog")
    if cog is not None and hasattr(cog, "_pre_react"):
        try:
            await cog._pre_react(message)
        except Exception:
            logger.warning("自慢共有の先付けリアクションに失敗しました message=%s", message.id, exc_info=True)
