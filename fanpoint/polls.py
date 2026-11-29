"""デイリーアンケートのプールと出題。"""

from __future__ import annotations

import json
import random
from typing import Any

from datetime import datetime

from fanpoint import messages as msg
from fanpoint.config import FANPOINT_POLL_POINTS, FANPOINT_POLL_SEED_PATH
from fanpoint.storage import FanpointStore
from fanpoint.timeutil import now
from logging_config import get_logger

logger = get_logger(__name__)

_BAR_WIDTH = 10


def ensure_seed(store: FanpointStore) -> None:
    if store.data.get("poll_seeded"):
        return
    path = FANPOINT_POLL_SEED_PATH
    if not path.exists():
        logger.warning("アンケートシードがない: %s code=FP-POLL-SEED-01", path)
        store.data["poll_seeded"] = True
        store.save()
        return
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        items = raw.get("polls") if isinstance(raw, dict) else None
        if not isinstance(items, list):
            raise ValueError("polls missing")
        pool = store.data.setdefault("poll_pool", [])
        for item in items:
            if not isinstance(item, dict):
                continue
            q = str(item.get("question") or "").strip()
            a = str(item.get("option_a") or "").strip()
            b = str(item.get("option_b") or "").strip()
            if q and a and b:
                pool.append({"question": q, "option_a": a, "option_b": b})
        store.data["poll_seeded"] = True
        store.save()
        logger.info("アンケートシードを投入した（%d 件）", len(pool))
    except Exception:
        logger.exception("アンケートシードの読み込みに失敗しました code=FP-POLL-SEED-02")
        store.data["poll_seeded"] = True
        store.save()


def add_poll(store: FanpointStore, question: str, option_a: str, option_b: str) -> int:
    pool = store.data.setdefault("poll_pool", [])
    pool.append(
        {
            "question": question.strip(),
            "option_a": option_a.strip(),
            "option_b": option_b.strip(),
        }
    )
    store.save()
    return len(pool)


def pool_count(store: FanpointStore) -> int:
    return len(store.data.get("poll_pool") or [])


def pop_random(store: FanpointStore) -> dict[str, str] | None:
    pool: list[Any] = store.data.setdefault("poll_pool", [])
    if not pool:
        return None
    idx = random.randrange(len(pool))
    item = pool.pop(idx)
    store.save()
    return item


def set_active(store: FanpointStore, poll: dict[str, Any] | None) -> None:
    store.data["active_poll"] = poll
    store.save()


def get_active(store: FanpointStore) -> dict[str, Any] | None:
    active = store.data.get("active_poll")
    return active if isinstance(active, dict) else None


def vote(
    store: FanpointStore,
    user_id: int,
    choice: str,
) -> tuple[str, int]:
    """戻り値: status ('ok'|'changed'|'closed'|'denied'), pts_awarded。"""
    from fanpoint.points import add_points

    active = get_active(store)
    if not active or active.get("closed"):
        return "closed", 0
    if choice not in {"a", "b"}:
        return "denied", 0

    votes: dict[str, str] = active.setdefault("votes", {})
    uid = str(user_id)
    prev = votes.get(uid)
    if prev == choice:
        return "changed", 0

    first = prev is None
    votes[uid] = choice
    pts = 0
    if first:
        pts = int(active.get("points") or FANPOINT_POLL_POINTS)
        add_points(store, user_id, pts, reason="poll")
        active.setdefault("awarded", {})[uid] = pts
    store.save()
    return ("ok" if first else "changed"), pts


def tallies(active: dict[str, Any]) -> tuple[int, int, int, int]:
    votes = active.get("votes") or {}
    a = sum(1 for v in votes.values() if v == "a")
    b = sum(1 for v in votes.values() if v == "b")
    total = a + b
    pa = int(round(100 * a / total)) if total else 0
    pb = (100 - pa) if total else 0
    if total and a + b > 0 and pa + pb != 100:
        pb = 100 - pa
    return a, b, pa, pb


def poll_day_label(active: dict[str, Any] | None = None) -> str:
    """見出し用 yyyy/M/d（active.day または今日）。"""
    raw = str((active or {}).get("day") or "").strip()
    if raw:
        try:
            d = datetime.strptime(raw, "%Y-%m-%d").date()
            return f"{d.year}/{d.month}/{d.day}"
        except ValueError:
            return raw
    n = now()
    return f"{n.year}/{n.month}/{n.day}"


def poll_header(active: dict[str, Any], *, closed: bool | None = None) -> str:
    is_closed = bool(active.get("closed") if closed is None else closed)
    day = poll_day_label(active)
    if is_closed:
        return msg.MSG_POLL_HEADER_CLOSED.format(day=day)
    return msg.MSG_POLL_HEADER.format(day=day)


def _bar(pct: int, *, width: int = _BAR_WIDTH) -> str:
    """塗り=█ のみ（残りトラックなし）。0% は空文字。"""
    filled = int(round(max(0, min(100, pct)) / 100 * width))
    filled = max(0, min(width, filled))
    return "█" * filled


def format_results_text(active: dict[str, Any]) -> str:
    a, b, pa, pb = tallies(active)
    oa = str(active.get("option_a") or "A")
    ob = str(active.get("option_b") or "B")
    total = a + b
    if total <= 0:
        return (
            f"{msg.MSG_POLL_EMPTY_VOTES}\n"
            f"{msg.MSG_POLL_OPTION_LINE_EMPTY.format(emoji=msg.MSG_EMOJI_POLL_A, label=oa)}\n"
            f"{msg.MSG_POLL_OPTION_LINE_EMPTY.format(emoji=msg.MSG_EMOJI_POLL_B, label=ob)}"
        )
    return (
        f"{msg.MSG_POLL_OPTION_LINE.format(emoji=msg.MSG_EMOJI_POLL_A, label=oa, bar=_bar(pa), pct=pa, count=a)}\n"
        f"\n"
        f"{msg.MSG_POLL_OPTION_LINE.format(emoji=msg.MSG_EMOJI_POLL_B, label=ob, bar=_bar(pb), pct=pb, count=b)}"
    )


def format_poll_content(active: dict[str, Any]) -> str:
    """旧 content= 投稿向け（互換）。新規は LayoutView を使う。"""
    q = active.get("question", "")
    pts = int(active.get("points") or FANPOINT_POLL_POINTS)
    parts = [
        poll_header(active),
        "",
        f"**{q}**",
        "",
        format_results_text(active),
    ]
    if not active.get("closed"):
        parts.extend(["", msg.MSG_POLL_FOOTER.format(pts=pts)])
    return "\n".join(parts)


def is_active_message(active: dict[str, Any] | None, message_id: int | None) -> bool:
    if not active or message_id is None:
        return False
    mid = active.get("message_id")
    try:
        return mid is not None and int(mid) == int(message_id)
    except (TypeError, ValueError):
        return False
