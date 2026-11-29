"""スタッフ審査の担当ロック（複数人同時操作の排他）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from fanpoint.timeutil import now

# 操作途中で放置されても他者が触れるようにする
CLAIM_TTL_SECONDS = 15 * 60
CLAIM_BY_KEY = "review_claimed_by"
CLAIM_AT_KEY = "review_claimed_at"


@dataclass
class ClaimResult:
    status: str  # ok / busy / gone
    holder_id: int = 0


def _parse_iso(raw: str) -> datetime | None:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        stamped = datetime.fromisoformat(text)
    except ValueError:
        return None
    if stamped.tzinfo is None:
        stamped = stamped.replace(tzinfo=now().tzinfo)
    return stamped


def claim_expired(row: dict[str, Any], *, ttl_seconds: int = CLAIM_TTL_SECONDS) -> bool:
    stamped = _parse_iso(str(row.get(CLAIM_AT_KEY) or ""))
    if stamped is None:
        return True
    return (now() - stamped).total_seconds() >= max(1, int(ttl_seconds))


def claim_holder_id(row: dict[str, Any]) -> int:
    try:
        return int(row.get(CLAIM_BY_KEY) or 0)
    except (TypeError, ValueError):
        return 0


def try_claim(
    row: dict[str, Any],
    by: int,
    *,
    pending_status: str,
    ttl_seconds: int = CLAIM_TTL_SECONDS,
) -> ClaimResult:
    """pending の行を by が担当する。同一担当の継続も ok。caller が save。"""
    if row.get("status") != pending_status:
        return ClaimResult(status="gone")
    holder = claim_holder_id(row)
    uid = int(by)
    if holder and holder != uid and not claim_expired(row, ttl_seconds=ttl_seconds):
        return ClaimResult(status="busy", holder_id=holder)
    row[CLAIM_BY_KEY] = uid
    row[CLAIM_AT_KEY] = now().isoformat()
    return ClaimResult(status="ok", holder_id=uid)


def refresh_claim(row: dict[str, Any], by: int) -> None:
    """操作継続時に TTL を延ばす。"""
    row[CLAIM_BY_KEY] = int(by)
    row[CLAIM_AT_KEY] = now().isoformat()


def clear_claim(row: dict[str, Any]) -> None:
    row[CLAIM_BY_KEY] = None
    row[CLAIM_AT_KEY] = None


def assert_claimer(
    row: dict[str, Any],
    by: int,
    *,
    pending_status: str,
    ttl_seconds: int = CLAIM_TTL_SECONDS,
) -> ClaimResult:
    """確定直前。担当者本人以外は busy。期限切れなら再取得可。"""
    return try_claim(
        row, by, pending_status=pending_status, ttl_seconds=ttl_seconds
    )
