"""ランキング集計・埋め込み・月次アーカイブ。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import discord

from fanpoint import messages as msg
from fanpoint.storage import FanpointStore
from fanpoint.timeutil import format_month_key_ja, format_ym, month_key, previous_month_key
from logging_config import get_logger

logger = get_logger(__name__)

TOP_N = 10
CUSTOM_RANK_ME = "fanpoint:rank:me"
CUSTOM_RANK_MONTHLY = "fanpoint:rank:monthly"
CUSTOM_RANK_TOTAL = "fanpoint:rank:total"

_change_hook: Callable[[], None] | None = None


def set_change_hook(callback: Callable[[], None] | None) -> None:
    global _change_hook
    _change_hook = callback


def notify_change() -> None:
    if _change_hook is not None:
        try:
            _change_hook()
        except Exception:
            logger.exception("ランキング更新フックに失敗しました code=FP-RANK-HOOK-01")


def merge_archive(store: FanpointStore, month: str, user_id: int, pts: int) -> None:
    if pts <= 0 or not month:
        return
    archives = store.data.setdefault("monthly_archives", {})
    rows = archives.setdefault(month, {})
    if not isinstance(rows, dict):
        rows = {}
        archives[month] = rows
    key = str(user_id)
    prev = int(rows.get(key) or 0)
    if pts > prev:
        rows[key] = pts


def ensure_month_user(store: FanpointStore, user_id: int, user: dict[str, Any]) -> None:
    """月跨ぎ時はアーカイブへ退避してから月間をリセット。"""
    mk = month_key()
    old = user.get("monthly_month") or ""
    if old == mk:
        return
    if old:
        merge_archive(store, old, user_id, int(user.get("monthly") or 0))
    user["monthly"] = 0
    user["monthly_month"] = mk


def roll_all_months(store: FanpointStore) -> None:
    """全ユーザーの月跨ぎを確定（アーカイブ＋リセット）。"""
    mk = month_key()
    users = store.data.setdefault("users", {})
    for uid_s, user in list(users.items()):
        if not isinstance(user, dict):
            continue
        try:
            uid = int(uid_s)
        except ValueError:
            continue
        ensure_month_user(store, uid, user)
        if not user.get("monthly_month"):
            user["monthly_month"] = mk
    store.save()


def snapshot_current_month(store: FanpointStore) -> str:
    """当月の月間 Pt をアーカイブへ反映（月末切替など、月跨ぎ前の確定用）。

    戻り値は month_key（YYYY-MM）。
    """
    mk = month_key()
    users = store.data.get("users") or {}
    for uid_s, user in users.items():
        if not isinstance(user, dict):
            continue
        if (user.get("monthly_month") or "") != mk:
            continue
        try:
            uid = int(uid_s)
        except ValueError:
            continue
        merge_archive(store, mk, uid, int(user.get("monthly") or 0))
    store.save()
    return mk


def archive_rows(store: FanpointStore, month: str) -> list[tuple[int, int]]:
    raw = (store.data.get("monthly_archives") or {}).get(month) or {}
    if not isinstance(raw, dict):
        return []
    rows: list[tuple[int, int]] = []
    for uid_s, pts in raw.items():
        try:
            rows.append((int(uid_s), int(pts)))
        except (TypeError, ValueError):
            continue
    rows.sort(key=lambda x: (-x[1], x[0]))
    return rows


def mark_history_posted(store: FanpointStore, month: str) -> None:
    posted = store.data.setdefault("history_posted", [])
    if month not in posted:
        posted.append(month)
        store.save()


def history_was_posted(store: FanpointStore, month: str) -> bool:
    posted = store.data.get("history_posted") or []
    return month in posted


def escape_md(text: str) -> str:
    """埋め込み用に Discord Markdown の特殊文字をエスケープする。"""
    out = text.replace("\\", "\\\\")
    for ch in ("`", "*", "_", "|", "~", ">", "#"):
        out = out.replace(ch, f"\\{ch}")
    return out


def leaderboard(
    store: FanpointStore,
    *,
    mode: str,
    exclude_user_ids: set[int] | frozenset[int] | None = None,
    allowed_user_ids: set[int] | frozenset[int] | None = None,
    limit: int = TOP_N,
) -> list[tuple[int, int]]:
    """mode: monthly | total。0点除外・上位 limit。

    allowed_user_ids があるときはその集合に含まれる人だけ（在籍フィルタ用）。
    """
    exclude = exclude_user_ids or set()
    mk = month_key()
    rows: list[tuple[int, int]] = []
    for uid_s, user in (store.data.get("users") or {}).items():
        if not isinstance(user, dict):
            continue
        try:
            uid = int(uid_s)
        except ValueError:
            continue
        if uid in exclude:
            continue
        if allowed_user_ids is not None and uid not in allowed_user_ids:
            continue
        if mode == "monthly":
            if (user.get("monthly_month") or "") != mk:
                pts = 0
            else:
                pts = int(user.get("monthly") or 0)
        else:
            pts = int(user.get("total") or 0)
        if pts <= 0:
            continue
        rows.append((uid, pts))
    rows.sort(key=lambda x: (-x[1], x[0]))
    return rows[:limit]


def full_ordered(
    store: FanpointStore,
    *,
    mode: str,
    exclude_user_ids: set[int] | frozenset[int] | None = None,
    allowed_user_ids: set[int] | frozenset[int] | None = None,
) -> list[tuple[int, int]]:
    return leaderboard(
        store,
        mode=mode,
        exclude_user_ids=exclude_user_ids,
        allowed_user_ids=allowed_user_ids,
        limit=10**9,
    )


def my_standing(
    store: FanpointStore,
    user_id: int,
    *,
    mode: str,
    exclude_user_ids: set[int] | frozenset[int] | None = None,
    allowed_user_ids: set[int] | frozenset[int] | None = None,
) -> tuple[int | None, int, int]:
    """(順位 or None=圏外, 自分の点, 掲載対象人数)。"""
    ordered = full_ordered(
        store,
        mode=mode,
        exclude_user_ids=exclude_user_ids,
        allowed_user_ids=allowed_user_ids,
    )
    pts_map = {uid: pts for uid, pts in ordered}
    my_pts = pts_map.get(user_id)
    if my_pts is None:
        # 0点／除外／非在籍でも残高は返す
        user = (store.data.get("users") or {}).get(str(user_id)) or {}
        if mode == "monthly":
            if (user.get("monthly_month") or "") == month_key():
                my_pts = int(user.get("monthly") or 0)
            else:
                my_pts = 0
        else:
            my_pts = int(user.get("total") or 0)
        return None, my_pts, len(ordered)
    rank = next(i for i, (uid, _) in enumerate(ordered, start=1) if uid == user_id)
    return rank, my_pts, len(ordered)


def _display_name(
    guild: discord.Guild | None,
    user_id: int,
    *,
    store: FanpointStore | None = None,
    max_len: int = 18,
) -> str:
    if guild is not None:
        member = guild.get_member(user_id)
        if member is not None:
            name = member.display_name
        else:
            from fanpoint.admin_seed import seed_label

            name = seed_label(store, user_id) or f"ユーザー {user_id}"
    else:
        from fanpoint.admin_seed import seed_label

        name = seed_label(store, user_id) or f"ユーザー {user_id}"
    if len(name) > max_len:
        name = name[: max_len - 1] + "…"
    return escape_md(name)

def _format_lines(
    guild: discord.Guild | None,
    rows: list[tuple[int, int]],
    *,
    store: FanpointStore | None = None,
) -> str:
    """1人2行＋空行。順位と名前を1行・Ptを次行。"""
    if not rows:
        return msg.MSG_RANK_EMPTY
    blocks: list[str] = []
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    for i, (uid, pts) in enumerate(rows, start=1):
        medal = medals.get(i, "▫️")
        name = _display_name(guild, uid, store=store)
        blocks.append(msg.MSG_RANK_ROW.format(medal=medal, rank=i, name=name, pts=pts))
    return "\n\n".join(blocks)


def build_toggle_embed(
    guild: discord.Guild | None,
    mode: str,
    rows: list[tuple[int, int]],
    *,
    store: FanpointStore | None = None,
) -> discord.Embed:
    body = _format_lines(guild, rows, store=store)
    if mode == "total":
        title = msg.MSG_RANK_TITLE_TOTAL
        head = msg.MSG_RANK_HEAD_TOTAL
        color = msg.MSG_RANK_COLOR_TOTAL
    else:
        title = msg.MSG_RANK_TITLE_MONTHLY
        head = msg.MSG_RANK_HEAD_MONTHLY.format(month_ja=format_ym())
        color = msg.MSG_RANK_COLOR_MONTHLY
    embed = discord.Embed(
        title=title,
        description=f"**{head}**\n\n{body}",
        color=color,
    )
    embed.set_footer(text=msg.MSG_RANK_FOOTER)
    return embed


def build_history_embed(month: str, rows: list[tuple[int, int]], guild: discord.Guild | None) -> discord.Embed:
    month_ja = format_month_key_ja(month)
    body = _format_lines(guild, rows[:TOP_N])
    embed = discord.Embed(
        title=msg.MSG_HISTORY_TITLE.format(month_ja=month_ja),
        description=f"{msg.MSG_HISTORY_DESC.format(month_ja=month_ja)}\n\n{body}",
        color=msg.MSG_RANK_COLOR_MONTHLY,
    )
    embed.set_footer(text=msg.MSG_RANK_FOOTER)
    return embed

def format_my_rank_text(
    store: FanpointStore,
    user_id: int,
    *,
    exclude_user_ids: set[int] | frozenset[int] | None = None,
    allowed_user_ids: set[int] | frozenset[int] | None = None,
) -> str:
    m_rank, m_pts, _ = my_standing(
        store,
        user_id,
        mode="monthly",
        exclude_user_ids=exclude_user_ids,
        allowed_user_ids=allowed_user_ids,
    )
    t_rank, t_pts, _ = my_standing(
        store,
        user_id,
        mode="total",
        exclude_user_ids=exclude_user_ids,
        allowed_user_ids=allowed_user_ids,
    )
    m_txt = msg.MSG_RANK_ME_RANK.format(rank=m_rank) if m_rank else msg.MSG_RANK_ME_OUT
    t_txt = msg.MSG_RANK_ME_RANK.format(rank=t_rank) if t_rank else msg.MSG_RANK_ME_OUT
    return msg.MSG_RANK_ME.format(
        monthly_rank=m_txt,
        monthly=m_pts,
        total_rank=t_txt,
        total=t_pts,
    )


def user_has_points(store: FanpointStore, user_id: int) -> bool:
    user = (store.data.get("users") or {}).get(str(user_id))
    if not isinstance(user, dict):
        return False
    return int(user.get("monthly") or 0) > 0 or int(user.get("total") or 0) > 0



def previous_month_key_safe() -> str:
    return previous_month_key()
