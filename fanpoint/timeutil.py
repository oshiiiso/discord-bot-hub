"""JST 日付・時刻ヘルパー。

ユーザー向け表示の基本形:
- 日時: yyyy年M月d日 HH:mm
- 年月のみ: yyyy年M月
- 秒が必要なときだけ: yyyy年M月d日 HH:mm:ss
内部キーは従来どおり YYYY-MM / YYYY-MM-DD。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from config import HUB_TZ

_JST_FALLBACK = timezone(timedelta(hours=9), name="JST")


def tz():
    try:
        return ZoneInfo(HUB_TZ)
    except Exception:
        return _JST_FALLBACK


def now() -> datetime:
    return datetime.now(tz())


def today_key(dt: datetime | None = None) -> str:
    d = dt or now()
    return d.strftime("%Y-%m-%d")


def month_key(dt: datetime | None = None) -> str:
    d = dt or now()
    return d.strftime("%Y-%m")


def previous_month_key(dt: datetime | None = None) -> str:
    d = dt or now()
    first = d.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    prev = first - timedelta(days=1)
    return prev.strftime("%Y-%m")


def format_ym(dt: datetime | None = None) -> str:
    """yyyy年M月"""
    d = dt or now()
    return f"{d.year}年{d.month}月"


def format_ymd_hm(dt: datetime | None = None) -> str:
    """yyyy年M月d日 HH:mm"""
    d = dt or now()
    return f"{d.year}年{d.month}月{d.day}日 {d.hour:02d}:{d.minute:02d}"


def format_ymd_hms(dt: datetime | None = None) -> str:
    """yyyy年M月d日 HH:mm:ss（秒精度が必要な表示用）"""
    d = dt or now()
    return (
        f"{d.year}年{d.month}月{d.day}日 "
        f"{d.hour:02d}:{d.minute:02d}:{d.second:02d}"
    )


def format_month_key_ja(key: str) -> str:
    """'YYYY-MM' → 'yyyy年M月'。壊れていれば key をそのまま返す。"""
    try:
        year_s, month_s = key.split("-", 1)
        return f"{int(year_s)}年{int(month_s)}月"
    except (TypeError, ValueError):
        return key


def parse_iso(raw: str | None) -> datetime | None:
    """ISO 文字列を JST aware datetime に。失敗時 None。"""
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=tz())
    return dt.astimezone(tz())


def format_iso_ymd_hm(raw: str | None, *, empty: str = "—") -> str:
    """保存用 ISO → ユーザー／管理向け yyyy年M月d日 HH:mm。"""
    dt = parse_iso(raw)
    if dt is None:
        return empty if not (raw or "").strip() else str(raw).strip()
    return format_ymd_hm(dt)