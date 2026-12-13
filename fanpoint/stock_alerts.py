"""運営補充が必要な在庫の残りわずか通知。"""

from __future__ import annotations

import discord

from bot_perms import SEND_PANEL, log_missing_channel_perms
from fanpoint import arts
from fanpoint import config as cfg
from fanpoint import messages as msg
from fanpoint import pets
from fanpoint import polls
from fanpoint.storage import FanpointStore, get_store
from logging_config import get_logger

logger = get_logger(__name__)

_ALERT_PET_WAITING = "pet_waiting"
_ALERT_ART_WAITING = "art_waiting"
_ALERT_POLL_POOL = "poll_pool"


def _ops_channel_id() -> int | None:
    # 絵審査CHには流さない（審査専用）。専用未設定なら質問スタッフCHのみ。
    for raw in (
        cfg.FANPOINT_OPS_NOTIFY_CHANNEL_ID,
        cfg.FANPOINT_QUESTION_STAFF_CHANNEL_ID,
    ):
        if raw:
            return int(raw)
    return None


def _threshold() -> int:
    return max(0, int(cfg.FANPOINT_STOCK_LOW_THRESHOLD))


def _alert_flags(store: FanpointStore) -> dict[str, bool]:
    raw = store.data.setdefault("ops_stock_alerts", {})
    if not isinstance(raw, dict):
        store.data["ops_stock_alerts"] = {}
        return store.data["ops_stock_alerts"]
    return raw


def _collect_low() -> list[tuple[str, str, int]]:
    """(alert_key, 表示ラベル, 現在数) で閾値以下のもの。"""
    thr = _threshold()
    out: list[tuple[str, str, int]] = []
    pet_w = len(pets.waiting_entries())
    art_w = len(arts.waiting_entries())
    if pet_w <= thr:
        out.append((_ALERT_PET_WAITING, msg.MSG_STOCK_LABEL_PET_WAITING, pet_w))
    if art_w <= thr:
        out.append((_ALERT_ART_WAITING, msg.MSG_STOCK_LABEL_ART_WAITING, art_w))
    store = get_store()
    poll_n = int(polls.pool_count(store))
    if poll_n <= thr:
        out.append((_ALERT_POLL_POOL, msg.MSG_STOCK_LABEL_POLL_POOL, poll_n))
    return out


async def check_and_notify_stock(bot: discord.Client) -> None:
    """閾値以下になった瞬間だけ運営CHへ通知。回復したらフラグを戻す。"""
    thr = _threshold()
    if thr < 0:
        return
    ch_id = _ops_channel_id()
    if not ch_id:
        return
    store = get_store()
    flags = _alert_flags(store)
    low = {k: (label, n) for k, label, n in _collect_low()}

    # 回復したキーはフラグ解除
    changed = False
    for key in list(flags.keys()):
        if key not in low and flags.get(key):
            flags[key] = False
            changed = True

    lines: list[str] = []
    for key, (label, n) in low.items():
        if flags.get(key):
            continue
        flags[key] = True
        changed = True
        lines.append(msg.MSG_STOCK_LOW_LINE.format(label=label, count=n, thr=thr))

    if changed:
        store.save()
    if not lines:
        return

    channel = bot.get_channel(ch_id)
    if channel is None:
        try:
            channel = await bot.fetch_channel(ch_id)
        except Exception:
            logger.debug("在庫アラート: CH取得失敗 id=%s", ch_id, exc_info=True)
            return
    if not isinstance(channel, discord.TextChannel):
        return
    if not log_missing_channel_perms(
        logger,
        channel,
        *SEND_PANEL,
        code="FP-STOCK-PERM-01",
        context="在庫残りわずか通知",
    ):
        return
    body = msg.MSG_STOCK_LOW_HEADER + "\n".join(lines)
    try:
        await channel.send(body)
    except discord.HTTPException:
        logger.info("在庫残りわずか通知の投稿失敗 ch=%s", ch_id, exc_info=True)
