"""加点・減点・日次枠。"""

from __future__ import annotations

from typing import Any

from fanpoint import config as cfg
from fanpoint.storage import FanpointStore, get_store
from fanpoint.timeutil import month_key, today_key


def ensure_month(user: dict[str, Any], *, store: FanpointStore | None = None, user_id: int | None = None) -> None:
    from fanpoint.ranking import ensure_month_user

    if store is not None and user_id is not None:
        ensure_month_user(store, user_id, user)
        return
    mk = month_key()
    if user.get("monthly_month") != mk:
        user["monthly"] = 0
        user["monthly_month"] = mk


def ensure_balance_field(user: dict[str, Any]) -> None:
    """残Ptフィールドを用意。未移行ユーザーは当時の total（＝旧・支払い残高）を残Ptにコピー。"""
    if "balance" in user:
        return
    user["balance"] = max(0, int(user.get("total") or 0))


def ensure_daily(user: dict[str, Any]) -> dict[str, Any]:
    day = today_key()
    daily = user.get("daily") or {}
    if daily.get("day") != day:
        daily = {
            "day": day,
            "chat_pts": 0,
            "info_posts": 0,
            "flex_posts": 0,
            "gquestion_threads": 0,
            "gquestion_replies": 0,
            "vc_creates": 0,
            "vc_joins": {},
            "vc_join_count": 0,
        }
        user["daily"] = daily
    return daily


def add_points(store: FanpointStore, user_id: int, amount: int, *, reason: str = "") -> int:
    """獲得・取り消し。月間獲得・累計獲得・残Ptを同じ量だけ動かす。"""
    if amount == 0:
        return 0
    user = store.user(user_id)
    ensure_month(user, store=store, user_id=user_id)
    ensure_balance_field(user)
    user["monthly"] = int(user.get("monthly") or 0) + amount
    user["total"] = int(user.get("total") or 0) + amount
    user["balance"] = int(user.get("balance") or 0) + amount
    if user["monthly"] < 0:
        user["monthly"] = 0
    if user["total"] < 0:
        user["total"] = 0
    if user["balance"] < 0:
        user["balance"] = 0
    store.save()
    from fanpoint.ranking import notify_change

    notify_change()
    return amount


def spend_total(
    store: FanpointStore,
    user_id: int,
    amount: int,
    *,
    save: bool = True,
) -> bool:
    """残Ptから減算。累計獲得・月間は変えない。save=False なら呼び出し側で一括保存。"""
    if amount <= 0:
        return True
    user = store.user(user_id)
    ensure_month(user, store=store, user_id=user_id)
    ensure_balance_field(user)
    wallet = int(user.get("balance") or 0)
    if wallet < amount:
        return False
    user["balance"] = wallet - amount
    if save:
        store.save()
    return True


def credit_balance(
    store: FanpointStore,
    user_id: int,
    amount: int,
    *,
    save: bool = True,
) -> int:
    """残Ptのみ戻す（質問箱の却下返金など）。累計獲得・月間は変えない。"""
    if amount <= 0:
        return 0
    user = store.user(user_id)
    ensure_month(user, store=store, user_id=user_id)
    ensure_balance_field(user)
    user["balance"] = int(user.get("balance") or 0) + int(amount)
    if save:
        store.save()
    return int(amount)


def balances(store: FanpointStore, user_id: int) -> tuple[int, int, int]:
    """(月間獲得, 累計獲得, 残Pt)。"""
    user = store.user(user_id)
    ensure_month(user, store=store, user_id=user_id)
    ensure_balance_field(user)
    return (
        int(user.get("monthly") or 0),
        int(user.get("total") or 0),
        int(user.get("balance") or 0),
    )


def balance(store: FanpointStore, user_id: int) -> tuple[int, int]:
    """(月間獲得, 残Pt)。ショップ等の支払い確認用。"""
    monthly, _earned, wallet = balances(store, user_id)
    return monthly, wallet


def _cap_line(used: int, maximum: int) -> tuple[int, int, int]:
    u = max(0, int(used))
    m = max(0, int(maximum))
    left = max(0, m - u)
    return u, m, left


def format_daily_show(store: FanpointStore, user_id: int) -> str:
    """管理 show 用の日次消化／残りの文言。"""
    from fanpoint import messages as msg
    from fanpoint.timeutil import today_key

    user = store.user(user_id)
    daily = ensure_daily(user)
    chat_u, chat_m, chat_l = _cap_line(daily.get("chat_pts") or 0, cfg.FANPOINT_CHAT_DAY_MAX)
    info_u, info_m, info_l = _cap_line(
        daily.get("info_posts") or 0, cfg.FANPOINT_INFO_DAY_POSTS
    )
    flex_u, flex_m, flex_l = _cap_line(
        daily.get("flex_posts") or 0, cfg.FANPOINT_FLEX_DAY_POSTS
    )
    gqt_u, gqt_m, gqt_l = _cap_line(
        daily.get("gquestion_threads") or 0, cfg.FANPOINT_GQUESTION_THREAD_DAY
    )
    gqr_u, gqr_m, gqr_l = _cap_line(
        daily.get("gquestion_replies") or 0, cfg.FANPOINT_GQUESTION_REPLY_DAY
    )
    vcc_u, vcc_m, vcc_l = _cap_line(
        daily.get("vc_creates") or 0, cfg.FANPOINT_VC_CREATE_DAY
    )
    vcj_u, vcj_m, vcj_l = _cap_line(
        daily.get("vc_join_count") or 0, cfg.FANPOINT_VC_JOIN_DAY
    )
    if user.get("omikuji_day") == today_key():
        omikuji = msg.ADM_SHOW_OMIKUJI_DONE.format(
            rank=str(user.get("omikuji_rank") or "—"),
            pts=int(user.get("omikuji_pts") or 0),
        )
    else:
        omikuji = msg.ADM_SHOW_OMIKUJI_OPEN

    def _row(label: str, used: int, maximum: int, left: int) -> str:
        return msg.ADM_SHOW_DAILY_ROW.format(
            label=label,
            used=used,
            maxw=maximum,
            left=left,
        )

    rows = "\n".join(
        [
            _row("雑談Pt", chat_u, chat_m, chat_l),
            _row("情報投稿", info_u, info_m, info_l),
            _row("自慢投稿", flex_u, flex_m, flex_l),
            _row("質問スレ", gqt_u, gqt_m, gqt_l),
            _row("質問返信", gqr_u, gqr_m, gqr_l),
            # 加点対象は当面「募集VC作成／参加」（募集のみは別途 SPEC で決める）
            _row("募集VC作成", vcc_u, vcc_m, vcc_l),
            _row("募集VC参加", vcj_u, vcj_m, vcj_l),
        ]
    )

    from fanpoint import questions as qmod

    q_cd = qmod.cooldown_remaining_seconds(user)
    if q_cd > 0:
        h, rem = divmod(q_cd, 3600)
        m, s = divmod(rem, 60)
        if h:
            q_cd_s = msg.ADM_SHOW_QUESTION_CD_LEFT.format(h=h, m=m, s=s)
        elif m:
            q_cd_s = msg.ADM_SHOW_QUESTION_CD_LEFT_MS.format(m=m, s=s)
        else:
            q_cd_s = msg.ADM_SHOW_QUESTION_CD_LEFT_S.format(s=s)
    else:
        q_cd_s = msg.ADM_SHOW_QUESTION_CD_OPEN
    q_free = (
        msg.ADM_SHOW_QUESTION_FREE_USED
        if user.get("question_used_free")
        else msg.ADM_SHOW_QUESTION_FREE_OPEN
    )

    return msg.ADM_SHOW_DAILY.format(
        day=str(daily.get("day") or today_key()),
        rows=rows,
        omikuji=omikuji,
        question_free=q_free,
        question_cd=q_cd_s,
    )




def try_chat_post(store: FanpointStore, user_id: int, message_id: int) -> int:
    user = store.user(user_id)
    daily = ensure_daily(user)
    if int(daily.get("chat_pts") or 0) >= cfg.FANPOINT_CHAT_DAY_MAX:
        return 0
    gain = min(cfg.FANPOINT_CHAT_POST, cfg.FANPOINT_CHAT_DAY_MAX - int(daily["chat_pts"]))
    if gain <= 0:
        return 0
    daily["chat_pts"] = int(daily["chat_pts"]) + gain
    _ledger_add(store, message_id, user_id, "post", gain)
    add_points(store, user_id, gain, reason="chat_post")
    return gain


def try_info_post(store: FanpointStore, user_id: int, message_id: int) -> int:
    user = store.user(user_id)
    daily = ensure_daily(user)
    if int(daily.get("info_posts") or 0) >= cfg.FANPOINT_INFO_DAY_POSTS:
        return 0
    daily["info_posts"] = int(daily["info_posts"]) + 1
    gain = cfg.FANPOINT_INFO_POST
    _ledger_add(store, message_id, user_id, "post", gain)
    add_points(store, user_id, gain, reason="info_post")
    return gain


def try_flex_post(store: FanpointStore, user_id: int, message_id: int) -> int:
    user = store.user(user_id)
    daily = ensure_daily(user)
    if int(daily.get("flex_posts") or 0) >= cfg.FANPOINT_FLEX_DAY_POSTS:
        return 0
    daily["flex_posts"] = int(daily["flex_posts"]) + 1
    gain = cfg.FANPOINT_FLEX_POST
    _ledger_add(store, message_id, user_id, "post", gain)
    add_points(store, user_id, gain, reason="flex_post")
    return gain


def try_gquestion_thread(store: FanpointStore, user_id: int, message_id: int) -> int:
    user = store.user(user_id)
    daily = ensure_daily(user)
    if int(daily.get("gquestion_threads") or 0) >= cfg.FANPOINT_GQUESTION_THREAD_DAY:
        return 0
    daily["gquestion_threads"] = int(daily["gquestion_threads"]) + 1
    gain = cfg.FANPOINT_GQUESTION_THREAD
    _ledger_add(store, message_id, user_id, "post", gain)
    add_points(store, user_id, gain, reason="gquestion_thread")
    return gain


def try_gquestion_reply(store: FanpointStore, user_id: int, message_id: int) -> int:
    user = store.user(user_id)
    daily = ensure_daily(user)
    if int(daily.get("gquestion_replies") or 0) >= cfg.FANPOINT_GQUESTION_REPLY_DAY:
        return 0
    daily["gquestion_replies"] = int(daily["gquestion_replies"]) + 1
    gain = cfg.FANPOINT_GQUESTION_REPLY
    _ledger_add(store, message_id, user_id, "post", gain)
    add_points(store, user_id, gain, reason="gquestion_reply")
    return gain


def _ledger_add(store: FanpointStore, message_id: int, user_id: int, kind: str, amount: int) -> None:
    ledger = store.data.setdefault("message_ledger", {})
    entry = ledger.setdefault(str(message_id), {"post": None, "reactions": []})
    if kind == "post":
        entry["post"] = {"user_id": user_id, "amount": amount}
    store.save()


def set_flex_attribution(store: FanpointStore, message_id: int, user_id: int) -> None:
    store.data.setdefault("flex_attribution", {})[str(message_id)] = user_id
    store.save()


def flex_owner(store: FanpointStore, message_id: int, author_id: int | None) -> int | None:
    mapped = store.data.get("flex_attribution", {}).get(str(message_id))
    if mapped is not None:
        return int(mapped)
    return author_id


def try_reaction(
    store: FanpointStore,
    *,
    message_id: int,
    reactor_id: int,
    owner_id: int | None,
    kind: str,
    within_notify_window: bool = True,
) -> tuple[int, int]:
    """戻り値: (受信付与, 送信付与)。"""
    if kind not in {"info", "flex", "notify"}:
        return 0, 0
    if kind == "notify" and not within_notify_window:
        return 0, 0
    # 自リアクションは受信・送信とも無効
    if owner_id is not None and owner_id == reactor_id:
        return 0, 0

    credits = store.data.setdefault("reaction_credits", {})
    credit_key = f"{message_id}:{reactor_id}"
    if credit_key in credits:
        return 0, 0

    recv = 0
    send = 0
    if kind in {"info", "flex"} and owner_id is not None:
        recv = cfg.FANPOINT_REACT_RECV
        add_points(store, owner_id, recv, reason="react_recv")
    if kind in {"info", "flex", "notify"}:
        send = cfg.FANPOINT_REACT_SEND
        add_points(store, reactor_id, send, reason="react_send")

    credits[credit_key] = {"recv": recv, "send": send, "owner_id": owner_id, "kind": kind}
    store.save()
    return recv, send


def undo_reaction(store: FanpointStore, message_id: int, reactor_id: int) -> None:
    credits = store.data.setdefault("reaction_credits", {})
    credit_key = f"{message_id}:{reactor_id}"
    entry = credits.pop(credit_key, None)
    if not entry:
        return
    send = int(entry.get("send") or 0)
    recv = int(entry.get("recv") or 0)
    owner_id = entry.get("owner_id")
    if send:
        add_points(store, reactor_id, -send, reason="react_send_undo")
    if recv and owner_id is not None:
        add_points(store, int(owner_id), -recv, reason="react_recv_undo")
    store.save()


def undo_message(store: FanpointStore, message_id: int) -> None:
    ledger = store.data.setdefault("message_ledger", {})
    entry = ledger.pop(str(message_id), None)
    if entry and entry.get("post"):
        post = entry["post"]
        add_points(store, int(post["user_id"]), -int(post["amount"]), reason="post_undo")
    # このメッセージへのリアクションクレジットも戻す
    credits = store.data.setdefault("reaction_credits", {})
    prefix = f"{message_id}:"
    for key in list(credits.keys()):
        if key.startswith(prefix):
            reactor_id = int(key.split(":", 1)[1])
            undo_reaction(store, message_id, reactor_id)
    store.data.get("flex_attribution", {}).pop(str(message_id), None)
    store.save()


def roll_omikuji(store: FanpointStore, user_id: int) -> tuple[str, int, str, str]:
    """('ok'|'done', pts, rank, text)。"""
    import random

    from fanpoint.omikuji_fortunes import fortune_for_pts, pick_text, rank_for_pts

    user = store.user(user_id)
    ensure_month(user, store=store, user_id=user_id)
    day = today_key()
    lo = cfg.FANPOINT_OMIKUJI_MIN
    hi = cfg.FANPOINT_OMIKUJI_MAX
    if user.get("omikuji_day") == day:
        pts = int(user.get("omikuji_pts") or 0)
        rank = str(user.get("omikuji_rank") or "") or rank_for_pts(pts, lo, hi)
        text = str(user.get("omikuji_text") or "") or pick_text(rank)
        return "done", pts, rank, text
    pts = random.randint(lo, hi)
    fortune = fortune_for_pts(pts, lo, hi)
    user["omikuji_day"] = day
    user["omikuji_pts"] = pts
    user["omikuji_rank"] = fortune.rank
    user["omikuji_text"] = fortune.text
    add_points(store, user_id, pts, reason="omikuji")
    return "ok", pts, fortune.rank, fortune.text

