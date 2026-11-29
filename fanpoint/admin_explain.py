"""debug explain（ユーザー状態の内訳）。"""

from __future__ import annotations

from typing import Any

from fanpoint import arts
from fanpoint import config as cfg
from fanpoint import messages as msg
from fanpoint import pets
from fanpoint import points
from fanpoint.storage import FanpointStore


def explain_user(store: FanpointStore, user_id: int) -> str:
    """管理者向け: 点・日次・CD・質問箱フラグなどの現状。"""
    monthly, total, wallet = points.balances(store, user_id)
    user = store.user(user_id)
    daily_block = points.format_daily_show(store, user_id)

    used_free = bool(user.get("question_used_free"))
    next_cost = 0 if not used_free else max(0, int(cfg.FANPOINT_QUESTION_COST))

    pet_cd = int(pets.cooldown_remaining(user_id))
    art_cd = int(arts.cooldown_remaining(user_id))
    pet_cd_s = (
        msg.ADM_EXPLAIN_CD_S.format(s=pet_cd) if pet_cd > 0 else msg.ADM_EXPLAIN_CD_NONE
    )
    art_cd_s = (
        msg.ADM_EXPLAIN_CD_S.format(s=art_cd) if art_cd > 0 else msg.ADM_EXPLAIN_CD_NONE
    )

    return msg.ADM_EXPLAIN_USER.format(
        user_id=user_id,
        monthly=monthly,
        total=total,
        wallet=wallet,
        daily=daily_block,
        q_next_cost=next_cost,
        pet_cd=pet_cd_s,
        art_cd=art_cd_s,
    )


def explain_message_scoring(
    *,
    kind: str | None,
    author_bot: bool,
    excluded: bool,
    empty_or_sticker_only: bool,
    is_thread: bool,
    daily: dict[str, Any],
) -> str:
    """メッセージ加点の可否（dry-run・状態を変えない）。"""
    if kind is None:
        return msg.ADM_EXPLAIN_MSG_OUT
    if kind == "buildcard":
        return msg.ADM_EXPLAIN_MSG_BUILDCARD
    if kind == "notify":
        return msg.ADM_EXPLAIN_MSG_NOTIFY.format(
            secs=cfg.FANPOINT_NOTIFY_REACTION_SECONDS,
            send=cfg.FANPOINT_REACT_SEND,
        )
    if author_bot:
        return msg.ADM_EXPLAIN_MSG_BOT
    if empty_or_sticker_only:
        return msg.ADM_EXPLAIN_MSG_EMPTY
    if excluded:
        return msg.ADM_EXPLAIN_MSG_EXCLUDED.format(kind=kind)

    if kind == "chat":
        used = int(daily.get("chat_pts") or 0)
        cap = cfg.FANPOINT_CHAT_DAY_MAX
        gain = min(cfg.FANPOINT_CHAT_POST, max(0, cap - used))
        if gain <= 0:
            return msg.ADM_EXPLAIN_MSG_CAP.format(kind="chat", used=used, cap=cap)
        return msg.ADM_EXPLAIN_MSG_OK.format(
            kind=kind, gain=gain, used=used, cap=cap, left=cap - used - gain
        )
    if kind == "info":
        used = int(daily.get("info_posts") or 0)
        cap = cfg.FANPOINT_INFO_DAY_POSTS
        if used >= cap:
            return msg.ADM_EXPLAIN_MSG_CAP.format(kind="info", used=used, cap=cap)
        return msg.ADM_EXPLAIN_MSG_OK_REACT.format(
            kind=kind,
            gain=cfg.FANPOINT_INFO_POST,
            used=used,
            cap=cap,
            left=cap - used - 1,
            recv=cfg.FANPOINT_REACT_RECV,
            send=cfg.FANPOINT_REACT_SEND,
        )
    if kind == "flex":
        used = int(daily.get("flex_posts") or 0)
        cap = cfg.FANPOINT_FLEX_DAY_POSTS
        if used >= cap:
            return msg.ADM_EXPLAIN_MSG_CAP.format(kind=kind, used=used, cap=cap)
        return msg.ADM_EXPLAIN_MSG_OK_REACT.format(
            kind=kind,
            gain=cfg.FANPOINT_FLEX_POST,
            used=used,
            cap=cap,
            left=cap - used - 1,
            recv=cfg.FANPOINT_REACT_RECV,
            send=cfg.FANPOINT_REACT_SEND,
        )
    if kind == "gquestion":
        if not is_thread:
            return msg.ADM_EXPLAIN_MSG_GQ_PARENT
        # スレ先頭か返信かは呼び出し側で分岐済みの想定。ここでは両パターンを併記
        t_used = int(daily.get("gquestion_threads") or 0)
        t_cap = cfg.FANPOINT_GQUESTION_THREAD_DAY
        r_used = int(daily.get("gquestion_replies") or 0)
        r_cap = cfg.FANPOINT_GQUESTION_REPLY_DAY
        return msg.ADM_EXPLAIN_MSG_GQ.format(
            thread_gain=cfg.FANPOINT_GQUESTION_THREAD,
            thread_used=t_used,
            thread_cap=t_cap,
            reply_gain=cfg.FANPOINT_GQUESTION_REPLY,
            reply_used=r_used,
            reply_cap=r_cap,
        )
    return msg.ADM_EXPLAIN_MSG_UNKNOWN.format(kind=kind)
