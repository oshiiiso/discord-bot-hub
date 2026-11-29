"""ペット／絵ガチャの共通ヘルパ（挙動は各モジュールの設定値に従う）。"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fanpoint.timeutil import format_ymd_hm, month_key, now, tz
from logging_config import get_logger

logger = get_logger(__name__)

IMAGE_EXTS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".gif"})
INDEX_NAME = "index.json"

STATE_WAITING = "waiting"
STATE_GACHA = "gacha"
STATE_SAVE_UNTIL = "save_until"

_EMPTY_INDEX: dict[str, Any] = {
    "version": 1,
    "next_id": 1,
    "entries": {},
    "gacha_order": [],
    "waiting_order": [],
    "promote_month": "",
    "promote_count": 0,
    "dms": [],
    "dm_fail_log": [],
}


def empty_index() -> dict[str, Any]:
    return deepcopy(_EMPTY_INDEX)


def is_image_path(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in IMAGE_EXTS


def format_obtained_ja(iso: str) -> str:
    if not iso:
        return "取得日時不明"
    try:
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=tz())
        else:
            dt = dt.astimezone(tz())
        return f"{format_ymd_hm(dt)}取得"
    except Exception:
        return "取得日時不明"


def compute_save_until(days: int, from_dt: datetime | None = None) -> datetime:
    """排出停止日から days 日後の 23:59（JST）。"""
    d = (from_dt or now()).astimezone(tz())
    end_day = (d + timedelta(days=int(days))).date()
    return datetime(end_day.year, end_day.month, end_day.day, 23, 59, 0, tzinfo=tz())


def format_save_until_ja(iso_or_dt: str | datetime | None) -> str:
    if iso_or_dt is None:
        return "-"
    try:
        if isinstance(iso_or_dt, datetime):
            dt = iso_or_dt
        else:
            dt = datetime.fromisoformat(str(iso_or_dt))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=tz())
        else:
            dt = dt.astimezone(tz())
        return f"{dt.year}年{dt.month}月{dt.day}日 23:59"
    except Exception:
        return "-"


def save_until_urgent(iso: str | None, *, ref: datetime | None = None) -> bool:
    if not iso:
        return False
    try:
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=tz())
        else:
            dt = dt.astimezone(tz())
        left = dt - (ref or now())
        return left <= timedelta(days=3)
    except Exception:
        return False


def alloc_id(data: dict[str, Any]) -> str:
    n = int(data.get("next_id") or 1)
    entries = data.setdefault("entries", {})
    while True:
        cand = f"{n:010d}"
        n += 1
        if cand not in entries:
            data["next_id"] = n
            return cand


def bump_next_id(data: dict[str, Any]) -> None:
    max_existing = 0
    for pid in data.get("entries") or {}:
        try:
            max_existing = max(max_existing, int(pid))
        except ValueError:
            continue
    data["next_id"] = max(int(data.get("next_id") or 1), max_existing + 1)


def ensure_promote_month(data: dict[str, Any], *, mk: str | None = None) -> None:
    key = mk or month_key()
    if str(data.get("promote_month") or "") != key:
        data["promote_month"] = key
        data["promote_count"] = 0


def remaining_promote_quota(data: dict[str, Any], monthly_max: int) -> int:
    ensure_promote_month(data)
    used = int(data.get("promote_count") or 0)
    return max(0, int(monthly_max) - used)


def write_jpeg_thumbnail(
    src: Path,
    dest: Path,
    *,
    max_px: int,
    quality: int,
    entry_id: str,
    kind_label: str,
) -> Path | None:
    """長辺 max_px の JPEG を用意。失敗時 None。"""
    if not src.is_file():
        return None
    try:
        if dest.is_file() and dest.stat().st_mtime >= src.stat().st_mtime:
            return dest
    except OSError:
        pass
    try:
        from PIL import Image

        with Image.open(src) as im:
            try:
                im.draft("RGB", (max_px, max_px))
            except Exception:
                pass
            im = im.convert("RGB")
            im.thumbnail((max_px, max_px), Image.Resampling.BILINEAR)
            dest.parent.mkdir(parents=True, exist_ok=True)
            im.save(
                dest,
                format="JPEG",
                quality=int(quality),
                optimize=True,
            )
        return dest
    except Exception:
        logger.warning(
            "%sサムネ生成に失敗しました id=%s",
            kind_label,
            entry_id,
            exc_info=True,
        )
        return None
