"""交換コードの新規表示（🆕・追加日）。検知日から3日後 23:59（JST）まで。"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from fanpoint.timeutil import now, parse_iso, tz

from .config import NEW_BADGE_DAYS


def format_added_date(dt: datetime) -> str:
    """yyyy/M/d（ゼロなし）。"""
    d = dt.astimezone(tz()) if dt.tzinfo else dt.replace(tzinfo=tz())
    return f"{d.year}/{d.month}/{d.day}"


def new_until(first_seen: datetime) -> datetime:
    """検知日のカレンダー＋NEW_BADGE_DAYS 日後の 23:59:59（JST）。"""
    d = first_seen.astimezone(tz()) if first_seen.tzinfo else first_seen.replace(tzinfo=tz())
    end_day = d.date() + timedelta(days=int(NEW_BADGE_DAYS))
    return datetime(
        end_day.year, end_day.month, end_day.day, 23, 59, 59, tzinfo=tz()
    )


def is_within_new_window(first_seen_raw: str | None, *, at: datetime | None = None) -> bool:
    dt = parse_iso(first_seen_raw) if first_seen_raw else None
    if dt is None:
        return False
    when = at or now()
    return when <= new_until(dt)


def merge_first_seen(
    previous: dict[str, Any],
    current: dict[str, Any],
    *,
    added_codes: set[str],
    stamp_new: bool,
) -> dict[str, Any]:
    """取得結果に first_seen を載せる。

    stamp_new=False（初回導入など）では新規でも first_seen を付けない（🆕を出さない）。
    再登場（added）は stamp_new=True のとき付け直し。
    """
    stamped_at = now().isoformat()
    out: dict[str, Any] = {}
    for code, info in current.items():
        row = dict(info) if isinstance(info, dict) else {"value": info}
        prev = previous.get(code) if isinstance(previous.get(code), dict) else {}
        if stamp_new and code in added_codes:
            row["first_seen"] = stamped_at
        elif prev.get("first_seen"):
            row["first_seen"] = prev["first_seen"]
        out[str(code)] = row
    return out
