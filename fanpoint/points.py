"""加点・減点・日次枠。"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from fanpoint import config as cfg
from fanpoint.storage import FanpointStore, get_store
from fanpoint.timeutil import month_key, now, parse_iso, today_key, tz

# Discord snowflake epoch（ミリ秒）
_DISCORD_EPOCH_MS = 1_420_070_400_000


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
            "letter_sends": 0,
            "collab_sends": 0,
            "inquiry_sends": 0,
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
    """残Ptから減算。累計獲得・月間は変えない。save=False なら呼び出し側で一括保存（flush推奨）。"""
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
        store.save(flush=True)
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
        store.save(flush=True)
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
    return msg.ADM_SHOW_DAILY.format(
        day=str(daily.get("day") or today_key()),
        rows=rows,
        omikuji=omikuji,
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


def try_gquestion_reply(
    store: FanpointStore, user_id: int, message_id: int, thread_id: int
) -> int:
    """スレ内返信。日合算ではなくユーザー×スレの加点回数上限。"""
    user = store.user(user_id)
    per_thread = user.setdefault("gquestion_reply_by_thread", {})
    key = str(thread_id)
    used = int(per_thread.get(key) or 0)
    cap = cfg.FANPOINT_GQUESTION_REPLY_PER_THREAD
    if used >= cap:
        return 0
    per_thread[key] = used + 1
    gain = cfg.FANPOINT_GQUESTION_REPLY
    _ledger_add(store, message_id, user_id, "post", gain)
    add_points(store, user_id, gain, reason="gquestion_reply")
    return gain


def gquestion_reply_used(store: FanpointStore, user_id: int, thread_id: int) -> int:
    user = store.user(user_id)
    per_thread = user.get("gquestion_reply_by_thread") or {}
    return int(per_thread.get(str(thread_id)) or 0)


def _iso_now() -> str:
    return now().isoformat()


def snowflake_datetime(snowflake: int) -> datetime | None:
    """Discord snowflake → おおよその作成時刻（JST）。失敗時 None。"""
    try:
        sid = int(snowflake)
    except (TypeError, ValueError):
        return None
    if sid < 0:
        return None
    ms = (sid >> 22) + _DISCORD_EPOCH_MS
    try:
        return datetime.fromtimestamp(ms / 1000.0, tz=tz())
    except (OverflowError, OSError, ValueError):
        return None


def _entry_datetime(raw_at: Any, *, snowflake: int | None) -> datetime | None:
    dt = parse_iso(str(raw_at) if raw_at is not None else None)
    if dt is not None:
        return dt
    if snowflake is not None:
        return snowflake_datetime(snowflake)
    return None


def _ledger_add(store: FanpointStore, message_id: int, user_id: int, kind: str, amount: int) -> None:
    ledger = store.data.setdefault("message_ledger", {})
    entry = ledger.setdefault(str(message_id), {"post": None, "reactions": []})
    if kind == "post":
        entry["post"] = {"user_id": user_id, "amount": amount}
    if not entry.get("at"):
        entry["at"] = _iso_now()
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

    credits[credit_key] = {
        "recv": recv,
        "send": send,
        "owner_id": owner_id,
        "kind": kind,
        "at": _iso_now(),
    }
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


def prune_point_ledgers(
    store: FanpointStore,
    *,
    keep_days: int | None = None,
    ref: datetime | None = None,
) -> dict[str, int]:
    """古い message_ledger / reaction_credits / flex_attribution を捨てる。

    保持窓より古い投稿の削除・リアクション解除では Pt を戻さない（帳簿が無いため）。
    """
    days = int(cfg.FANPOINT_LEDGER_KEEP_DAYS if keep_days is None else keep_days)
    days = max(1, days)
    cutoff = (ref or now()) - timedelta(days=days)
    removed_ledger = 0
    removed_credits = 0
    removed_flex = 0

    ledger = store.data.setdefault("message_ledger", {})
    for key in list(ledger.keys()):
        row = ledger.get(key)
        at_raw = row.get("at") if isinstance(row, dict) else None
        try:
            sid = int(key)
        except (TypeError, ValueError):
            sid = None
        dt = _entry_datetime(at_raw, snowflake=sid)
        if dt is None or dt < cutoff:
            ledger.pop(key, None)
            removed_ledger += 1

    credits = store.data.setdefault("reaction_credits", {})
    for key in list(credits.keys()):
        row = credits.get(key)
        at_raw = row.get("at") if isinstance(row, dict) else None
        sid = None
        left = str(key).split(":", 1)[0]
        try:
            sid = int(left)
        except (TypeError, ValueError):
            pass
        dt = _entry_datetime(at_raw, snowflake=sid)
        if dt is None or dt < cutoff:
            credits.pop(key, None)
            removed_credits += 1

    flex = store.data.setdefault("flex_attribution", {})
    for key in list(flex.keys()):
        try:
            sid = int(key)
        except (TypeError, ValueError):
            sid = None
        dt = snowflake_datetime(sid) if sid is not None else None
        if dt is None or dt < cutoff:
            flex.pop(key, None)
            removed_flex += 1

    total = removed_ledger + removed_credits + removed_flex
    if total:
        store.save(flush=True)
    return {
        "ledger": removed_ledger,
        "credits": removed_credits,
        "flex": removed_flex,
    }


def _submit_day_key(created_at: str | None) -> str:
    """投稿日（JST）のキー。パース失敗時は今日。"""
    raw = (created_at or "").strip()
    if raw:
        try:
            from datetime import datetime

            from fanpoint.timeutil import now

            stamped = datetime.fromisoformat(raw)
            if stamped.tzinfo is None:
                stamped = stamped.replace(tzinfo=now().tzinfo)
            return stamped.astimezone(now().tzinfo).date().isoformat()
        except ValueError:
            pass
    return today_key()


def grant_art_accept_points(
    store: FanpointStore,
    user_id: int,
    *,
    count: int,
    created_at: str | None,
) -> int:
    """絵採用 Pt。count 枚分のうち、投稿日の日上限内だけ付与。付与合計を返す。"""
    if user_id <= 0 or count <= 0:
        return 0
    gain_each = max(0, int(cfg.FANPOINT_ART_ACCEPT_POINTS))
    day_max = max(0, int(cfg.FANPOINT_ART_ACCEPT_DAY_MAX))
    if gain_each <= 0 or day_max <= 0:
        return 0
    day = _submit_day_key(created_at)
    user = store.user(user_id)
    by_day = user.setdefault("art_accept_by_submit_day", {})
    used = int(by_day.get(day) or 0)
    left = max(0, day_max - used)
    n = min(int(count), left)
    if n <= 0:
        return 0
    by_day[day] = used + n
    total_gain = gain_each * n
    add_points(store, user_id, total_gain, reason="art_accept")
    return total_gain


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

