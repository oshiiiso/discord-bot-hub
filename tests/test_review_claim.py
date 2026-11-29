"""スタッフ審査の担当ロック（単体）。二人同時はここで担保する。"""

from __future__ import annotations

from datetime import timedelta

from fanpoint.review_claim import (
    CLAIM_AT_KEY,
    CLAIM_BY_KEY,
    claim_expired,
    clear_claim,
    try_claim,
)
from fanpoint.timeutil import now


def test_try_claim_same_user_ok() -> None:
    row = {"status": "pending", CLAIM_BY_KEY: None, CLAIM_AT_KEY: None}
    first = try_claim(row, 10, pending_status="pending")
    assert first.status == "ok"
    second = try_claim(row, 10, pending_status="pending")
    assert second.status == "ok"
    assert int(row[CLAIM_BY_KEY]) == 10


def test_try_claim_other_user_busy() -> None:
    row = {"status": "pending", CLAIM_BY_KEY: None, CLAIM_AT_KEY: None}
    assert try_claim(row, 10, pending_status="pending").status == "ok"
    busy = try_claim(row, 20, pending_status="pending")
    assert busy.status == "busy"
    assert busy.holder_id == 10
    assert int(row[CLAIM_BY_KEY]) == 10


def test_try_claim_gone_when_not_pending() -> None:
    row = {"status": "accepted", CLAIM_BY_KEY: None, CLAIM_AT_KEY: None}
    assert try_claim(row, 10, pending_status="pending").status == "gone"


def test_clear_claim_allows_other() -> None:
    row = {"status": "pending", CLAIM_BY_KEY: None, CLAIM_AT_KEY: None}
    try_claim(row, 10, pending_status="pending")
    clear_claim(row)
    assert try_claim(row, 20, pending_status="pending").status == "ok"
    assert int(row[CLAIM_BY_KEY]) == 20


def test_expired_claim_can_be_taken() -> None:
    row = {
        "status": "pending",
        CLAIM_BY_KEY: 10,
        CLAIM_AT_KEY: (now() - timedelta(minutes=20)).isoformat(),
    }
    assert claim_expired(row, ttl_seconds=15 * 60) is True
    taken = try_claim(row, 20, pending_status="pending", ttl_seconds=15 * 60)
    assert taken.status == "ok"
    assert int(row[CLAIM_BY_KEY]) == 20


def test_fresh_claim_not_expired() -> None:
    row = {
        "status": "pending",
        CLAIM_BY_KEY: 10,
        CLAIM_AT_KEY: now().isoformat(),
    }
    assert claim_expired(row, ttl_seconds=15 * 60) is False
    busy = try_claim(row, 20, pending_status="pending", ttl_seconds=15 * 60)
    assert busy.status == "busy"
