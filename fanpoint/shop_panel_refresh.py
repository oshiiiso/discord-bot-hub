"""ショップパネルの在庫0ボタンをメッセージ側へ反映する。"""

from __future__ import annotations

import discord

from bot_perms import SEND_PANEL, log_missing_channel_perms
from fanpoint import config as cfg
from fanpoint.storage import get_store
from fanpoint.views import ShopPanelView
from logging_config import get_logger

logger = get_logger(__name__)

# ショップボタンの disabled に効く変更が起きたら必ず呼ぶこと。
# 呼び出し元の目安:
# - purge: pets / arts / seals / shop
# - pet/art: promote / retire / delete（コマンド・list UI）
# - 月次投入
# - 色・肩書き追加／商品削除、シール add（購入可）／remove
# - ガチャ当選でプールが空になった直後


async def refresh_shop_panel(bot: discord.Client) -> bool:
    """設置済みショップパネルを最新の disabled 状態で差し替え。成功で True。

    Components V2（LayoutView）は edit(view=) だけでは disabled が残ることがあるため、
    shop setup と同じく旧メッセージ削除→再投稿する。
    """
    ch_id = int(cfg.FANPOINT_SHOP_CHANNEL_ID or 0)
    if not ch_id:
        return False
    store = get_store()
    panels = store.data.setdefault("panels", {})
    mid = panels.get("shop_message_id")
    if not mid:
        return False
    channel = bot.get_channel(ch_id)
    if channel is None:
        try:
            channel = await bot.fetch_channel(ch_id)
        except Exception:
            logger.debug("ショップパネル更新: CH取得失敗", exc_info=True)
            return False
    # setup と同じく TextChannel のみ（Thread は GuildChannel ではない）
    if not isinstance(channel, discord.TextChannel):
        return False
    if not log_missing_channel_perms(
        logger,
        channel,
        *SEND_PANEL,
        code="FP-SHOP-PERM-01",
        context="ショップパネル自動更新",
    ):
        return False

    try:
        old = await channel.fetch_message(int(mid))
    except discord.HTTPException:
        old = None

    view = ShopPanelView()
    try:
        sent = await channel.send(view=view)
    except discord.HTTPException:
        logger.info("ショップパネル再投稿失敗 old=%s", mid, exc_info=True)
        return False

    panels["shop_message_id"] = sent.id
    store.save()
    bot.add_view(view)

    if old is not None:
        try:
            await old.delete()
        except discord.HTTPException:
            logger.debug("旧ショップパネル削除をスキップしました id=%s", mid, exc_info=True)
    return True
