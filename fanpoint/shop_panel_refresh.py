"""ショップパネルの在庫0ボタンをメッセージ側へ反映する。"""

from __future__ import annotations

import discord

from bot_perms import SEND_PANEL, log_missing_channel_perms
from fanpoint import arts
from fanpoint import config as cfg
from fanpoint import pets
from fanpoint import seals as seal_mod
from fanpoint import shop_colors
from fanpoint import shop_shoulders
from fanpoint.panel_message import edit_or_repost_layout
from fanpoint.storage import get_store
from fanpoint.views import (
    CUSTOM_ART_GACHA,
    CUSTOM_CARD_SEAL,
    CUSTOM_COLOR,
    CUSTOM_PET_GACHA,
    CUSTOM_SHOULDER,
    ShopPanelView,
)
from logging_config import get_logger

logger = get_logger(__name__)

# ショップボタンの disabled に効く変更が起きたら必ず呼ぶこと。
# 呼び出し元の目安:
# - purge: pets / arts / seals / shop
# - pet/art: promote / retire / delete（コマンド・list UI）
# - 月次投入
# - 色・肩書き追加／商品削除、シール add（購入可）／remove
# - ガチャ当選でプールが空になった直後


def expected_shop_disabled() -> dict[str, bool]:
    return {
        CUSTOM_PET_GACHA: not bool(pets.gacha_entries()),
        CUSTOM_ART_GACHA: not bool(arts.gacha_entries()),
        CUSTOM_COLOR: not bool(shop_colors.color_items()),
        CUSTOM_SHOULDER: not bool(shop_shoulders.shoulder_items()),
        CUSTOM_CARD_SEAL: not bool(seal_mod.list_buyable_seals()),
    }


async def refresh_shop_panel(bot: discord.Client) -> bool:
    """設置済みショップパネルを最新の disabled／文言で更新。成功で True。

    edit を試し、失敗または disabled が期待と違う場合のみ再投稿する。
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

    view = ShopPanelView()
    expect = expected_shop_disabled()
    try:
        sent = await edit_or_repost_layout(
            channel,
            old_message_id=int(mid),
            view=view,
            expect_disabled=expect,
        )
    except discord.HTTPException:
        logger.info("ショップパネル更新失敗 old=%s", mid, exc_info=True)
        return False

    panels["shop_message_id"] = sent.id
    store.save()
    bot.add_view(view)

    try:
        from fanpoint.stock_alerts import check_and_notify_stock

        await check_and_notify_stock(bot)
    except Exception:
        logger.debug("在庫アラート処理をスキップ", exc_info=True)
    return True
