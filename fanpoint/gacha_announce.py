"""ガチャ更新のお知らせ（雑談CH・@everyone）。"""

from __future__ import annotations

import discord

from fanpoint import config as cfg
from fanpoint import messages as msg
from logging_config import get_logger

logger = get_logger(__name__)


def resolve_announce_channel_id() -> int | None:
    """専用 env があればそれ。なければ chat kind の先頭。"""
    if cfg.FANPOINT_GACHA_ANNOUNCE_CHANNEL_ID:
        return int(cfg.FANPOINT_GACHA_ANNOUNCE_CHANNEL_ID)
    for channel_id, kind in cfg.FANPOINT_CHANNEL_KINDS.items():
        if kind == "chat":
            return int(channel_id)
    return None


def shop_channel_mention() -> str:
    """案内文用。FANPOINT_SHOP_CHANNEL_ID があれば <#id>、なければ名称フォールバック。"""
    sid = int(cfg.FANPOINT_SHOP_CHANNEL_ID or 0)
    if sid:
        return f"<#{sid}>"
    return msg.MSG_GACHA_ANNOUNCE_SHOP_FALLBACK


async def announce_pool_update(
    bot: discord.Client,
    *,
    pool: str,
    source: str,
    promoted_count: int,
) -> None:
    """pool: pet / art。source: monthly / promote。投入0件なら何もしない。"""
    if promoted_count <= 0:
        return
    channel_id = resolve_announce_channel_id()
    if not channel_id:
        logger.warning(
            "ガチャ更新お知らせをスキップしました（雑談CH未設定） code=FP-GACHA-ANNOUNCE-01"
        )
        return
    channel = bot.get_channel(channel_id)
    if channel is None:
        try:
            channel = await bot.fetch_channel(channel_id)
        except discord.HTTPException:
            logger.warning(
                "ガチャ更新お知らせCHの取得に失敗しました channel_id=%s code=FP-GACHA-ANNOUNCE-02",
                channel_id,
            )
            return
    if not isinstance(channel, discord.TextChannel):
        logger.warning(
            "ガチャ更新お知らせ先がテキストCHではない channel_id=%s code=FP-GACHA-ANNOUNCE-03",
            channel_id,
        )
        return
    pool_label = (
        msg.MSG_GACHA_ANNOUNCE_POOL_PET
        if pool == "pet"
        else msg.MSG_GACHA_ANNOUNCE_POOL_ART
    )
    shop = shop_channel_mention()
    if source == "monthly":
        body = msg.MSG_GACHA_ANNOUNCE_MONTHLY.format(
            pool=pool_label, count=promoted_count, shop=shop
        )
    else:
        body = msg.MSG_GACHA_ANNOUNCE_PROMOTE.format(
            pool=pool_label, count=promoted_count, shop=shop
        )
    content = f"@everyone\n{body}"
    try:
        # チャンネルメンションは表記用（通知は everyone のみ）
        await channel.send(
            content,
            allowed_mentions=discord.AllowedMentions(everyone=True, users=False, roles=False),
        )
        logger.info(
            "ガチャ更新をお知らせしました pool=%s source=%s count=%s channel_id=%s",
            pool,
            source,
            promoted_count,
            channel_id,
        )
    except discord.HTTPException:
        logger.exception(
            "ガチャ更新お知らせの投稿に失敗しました channel_id=%s code=FP-GACHA-ANNOUNCE-04",
            channel_id,
        )
