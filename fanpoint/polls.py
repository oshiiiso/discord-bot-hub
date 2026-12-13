"""デイリーアンケートのプールと出題。"""

from __future__ import annotations

import csv
import json
import random
from io import StringIO
from typing import Any

from datetime import datetime

from fanpoint import messages as msg
from fanpoint.config import FANPOINT_POLL_POINTS, FANPOINT_POLL_SEED_PATH
from fanpoint.storage import FanpointStore
from fanpoint.timeutil import now
from logging_config import get_logger

logger = get_logger(__name__)

_BAR_WIDTH = 10
POLL_IMPORT_MAX_BYTES = 512 * 1024
POLL_IMPORT_MAX_ITEMS = 2000
POLL_LIST_PAGE_SIZE = 20


class PollImportError(Exception):
    """一括投入の形式・上限エラー。code は FP-POLL-IMPORT-*。"""

    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(detail)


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


def add_polls(store: FanpointStore, items: list[dict[str, str]]) -> int:
    """一括追記。戻り値は投入後のプール件数。"""
    pool = store.data.setdefault("poll_pool", [])
    for item in items:
        pool.append(
            {
                "question": str(item["question"]).strip(),
                "option_a": str(item["option_a"]).strip(),
                "option_b": str(item["option_b"]).strip(),
            }
        )
    store.save()
    return len(pool)


def _poll_item(question: str, option_a: str, option_b: str) -> dict[str, str] | None:
    q = question.strip()
    a = option_a.strip()
    b = option_b.strip()
    if not (q and a and b):
        return None
    return {"question": q, "option_a": a, "option_b": b}


def _detect_poll_format(filename: str, text: str) -> str:
    name = (filename or "").lower()
    if name.endswith(".json"):
        return "json"
    if name.endswith(".txt"):
        return "txt"
    stripped = text.lstrip()
    if stripped.startswith("{") or stripped.startswith("["):
        return "json"
    return "txt"


def _parse_poll_txt(text: str) -> list[dict[str, str]]:
    """1行1問: 質問,選択肢A,選択肢B（CSV。必要ならダブルクォートでカンマを含める）。"""
    items: list[dict[str, str]] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        try:
            rows = list(csv.reader(StringIO(s)))
        except csv.Error as e:
            raise PollImportError(
                "FP-POLL-IMPORT-01",
                f"{line_no}行目: CSV として読めない（{e}）",
            ) from e
        if len(rows) != 1 or len(rows[0]) != 3:
            raise PollImportError(
                "FP-POLL-IMPORT-01",
                f"{line_no}行目: 「質問,選択肢A,選択肢B」形式ではない",
            )
        parts = [p.strip() for p in rows[0]]
        item = _poll_item(parts[0], parts[1], parts[2])
        if item is None:
            raise PollImportError(
                "FP-POLL-IMPORT-01",
                f"{line_no}行目: 質問または選択肢が空",
            )
        items.append(item)
    return items


def _parse_poll_json(text: str) -> list[dict[str, str]]:
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as e:
        raise PollImportError(
            "FP-POLL-IMPORT-01",
            f"JSON として読めない（{e.msg}）",
        ) from e
    if isinstance(raw, dict):
        entries = raw.get("polls")
    elif isinstance(raw, list):
        entries = raw
    else:
        raise PollImportError("FP-POLL-IMPORT-01", "JSON の形が不正（polls 配列が必要）")
    if not isinstance(entries, list):
        raise PollImportError("FP-POLL-IMPORT-01", "JSON の形が不正（polls 配列が必要）")
    items: list[dict[str, str]] = []
    for i, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            raise PollImportError(
                "FP-POLL-IMPORT-01",
                f"polls[{i}]: オブジェクトではない",
            )
        item = _poll_item(
            str(entry.get("question") or ""),
            str(entry.get("option_a") or ""),
            str(entry.get("option_b") or ""),
        )
        if item is None:
            raise PollImportError(
                "FP-POLL-IMPORT-01",
                f"polls[{i}]: question／option_a／option_b が空",
            )
        items.append(item)
    return items


def parse_poll_file(filename: str, raw: bytes | str) -> list[dict[str, str]]:
    """txt／json をパース。上限・空・形式不正は PollImportError。"""
    if isinstance(raw, str):
        data = raw.encode("utf-8")
    else:
        data = raw
    if len(data) > POLL_IMPORT_MAX_BYTES:
        raise PollImportError(
            "FP-POLL-IMPORT-02",
            f"ファイルが大きすぎる（上限 {POLL_IMPORT_MAX_BYTES} バイト）",
        )
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise PollImportError(
            "FP-POLL-IMPORT-01",
            "UTF-8 テキストとして読めない",
        ) from e
    fmt = _detect_poll_format(filename, text)
    if fmt == "json":
        items = _parse_poll_json(text)
    else:
        items = _parse_poll_txt(text)
    if not items:
        raise PollImportError("FP-POLL-IMPORT-01", "有効なアンケートが1件もない")
    if len(items) > POLL_IMPORT_MAX_ITEMS:
        raise PollImportError(
            "FP-POLL-IMPORT-02",
            f"件数が多すぎる（上限 {POLL_IMPORT_MAX_ITEMS} 件）",
        )
    return items


def _as_poll_item(raw: Any) -> dict[str, str] | None:
    if not isinstance(raw, dict):
        return None
    q = str(raw.get("question") or "").strip()
    a = str(raw.get("option_a") or "").strip()
    b = str(raw.get("option_b") or "").strip()
    if not (q and a and b):
        return None
    return {"question": q, "option_a": a, "option_b": b}


def get_forced_next(store: FanpointStore) -> dict[str, str] | None:
    return _as_poll_item(store.data.get("poll_next"))


def pool_count(store: FanpointStore) -> int:
    n = len(store.data.get("poll_pool") or [])
    if get_forced_next(store) is not None:
        n += 1
    return n


def pop_random(store: FanpointStore) -> dict[str, str] | None:
    pool: list[Any] = store.data.setdefault("poll_pool", [])
    if not pool:
        return None
    idx = random.randrange(len(pool))
    item = pool.pop(idx)
    store.save()
    return item


def pop_for_post(store: FanpointStore) -> dict[str, str] | None:
    """次出題予約があればそれを、なければプールからランダムに取り出す。"""
    forced = get_forced_next(store)
    if forced is not None:
        store.data["poll_next"] = None
        store.save()
        return forced
    return pop_random(store)


def set_forced_next(store: FanpointStore, no: int) -> dict[str, str] | None:
    """list の No（1始まり）を次出題に予約。範囲外は None。

    既に予約がある場合はプール末尾へ戻してから差し替える。
    """
    pool: list[Any] = store.data.setdefault("poll_pool", [])
    idx = int(no) - 1
    if idx < 0 or idx >= len(pool):
        return None
    raw = pool.pop(idx)
    item = _as_poll_item(raw)
    if item is None:
        pool.insert(idx, raw)
        return None
    prev = get_forced_next(store)
    if prev is not None:
        pool.append(prev)
    store.data["poll_next"] = item
    store.save()
    return item


def format_pool_page(
    store: FanpointStore,
    *,
    page: int = 1,
) -> tuple[str, int, int, int]:
    """No 付き一覧の1ページ。戻り値: preview, pool件数, page(1始まり), pages。

    No はプール内の選択用（出題順ではない）。予約分は含まない。
    """
    pool: list[Any] = list(store.data.get("poll_pool") or [])
    count = len(pool)
    if count == 0:
        return "（空）", 0, 1, 1
    pages = (count + POLL_LIST_PAGE_SIZE - 1) // POLL_LIST_PAGE_SIZE
    page = max(1, min(int(page), pages))
    start = (page - 1) * POLL_LIST_PAGE_SIZE
    chunk = pool[start : start + POLL_LIST_PAGE_SIZE]
    lines = [
        f"{start + i + 1}. {p.get('question') or '—'}"
        for i, p in enumerate(chunk)
    ]
    return "\n".join(lines), count, page, pages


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


def format_open_choices_text(active: dict[str, Any]) -> str:
    """受付中の公開用。集計なしで選択肢名だけ。"""
    oa = str(active.get("option_a") or "A")
    ob = str(active.get("option_b") or "B")
    return msg.MSG_POLL_OPEN_CHOICES.format(option_a=oa, option_b=ob)


def format_results_text(active: dict[str, Any]) -> str:
    a, b, pa, pb = tallies(active)
    oa = str(active.get("option_a") or "A")
    ob = str(active.get("option_b") or "B")
    total = a + b
    if total <= 0:
        return (
            f"{msg.MSG_POLL_EMPTY_VOTES}\n"
            f"{msg.MSG_POLL_OPTION_LINE_EMPTY.format(label=oa)}\n"
            f"{msg.MSG_POLL_OPTION_LINE_EMPTY.format(label=ob)}"
        )
    return (
        f"{msg.MSG_POLL_OPTION_LINE.format(label=oa, bar=_bar(pa), pct=pa, count=a)}\n"
        f"\n"
        f"{msg.MSG_POLL_OPTION_LINE.format(label=ob, bar=_bar(pb), pct=pb, count=b)}"
    )


def format_poll_content(active: dict[str, Any]) -> str:
    """旧 content= 投稿向け（互換）。新規は LayoutView を使う。"""
    q = active.get("question", "")
    pts = int(active.get("points") or FANPOINT_POLL_POINTS)
    is_closed = bool(active.get("closed"))
    parts = [
        poll_header(active),
        "",
        f"**{q}**",
        "",
    ]
    if is_closed:
        parts.append(format_results_text(active))
    else:
        parts.append(format_open_choices_text(active))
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
