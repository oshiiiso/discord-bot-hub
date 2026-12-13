"""加点帳簿の掃除と遅延保存。"""

from __future__ import annotations

import json
import time
from datetime import timedelta
from pathlib import Path

from fanpoint import config as cfg
from fanpoint.points import (
    prune_point_ledgers,
    snowflake_datetime,
    undo_message,
    undo_reaction,
)
from fanpoint.storage import FanpointStore
from fanpoint.timeutil import now


def _snowflake_at(dt) -> int:
    """おおよその Discord snowflake（テスト用）。"""
    ms = int(dt.timestamp() * 1000)
    return max(0, (ms - 1_420_070_400_000) << 22)


def test_snowflake_datetime_roundtrip() -> None:
    dt = now().replace(microsecond=0)
    sid = _snowflake_at(dt)
    got = snowflake_datetime(sid)
    assert got is not None
    assert abs((got - dt).total_seconds()) < 2


def test_prune_by_at_and_snowflake(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_LEDGER_KEEP_DAYS", 90)
    store = FanpointStore(tmp_path / "fp.json")
    ref = now()
    old_id = _snowflake_at(ref - timedelta(days=100))
    new_id = _snowflake_at(ref - timedelta(days=10))
    mid_at = (ref - timedelta(days=100)).isoformat()

    store.data["message_ledger"] = {
        str(old_id): {"post": {"user_id": 1, "amount": 1}, "reactions": []},
        str(new_id): {"post": {"user_id": 2, "amount": 1}, "reactions": []},
        "999": {
            "post": {"user_id": 3, "amount": 1},
            "reactions": [],
            "at": mid_at,
        },
    }
    store.data["reaction_credits"] = {
        f"{old_id}:10": {"recv": 1, "send": 2, "owner_id": 1, "kind": "info"},
        f"{new_id}:10": {
            "recv": 1,
            "send": 2,
            "owner_id": 2,
            "kind": "info",
            "at": (ref - timedelta(days=5)).isoformat(),
        },
    }
    store.data["flex_attribution"] = {str(old_id): 1, str(new_id): 2}
    store.save(flush=True)

    stats = prune_point_ledgers(store, keep_days=90, ref=ref)
    assert stats["ledger"] >= 2  # old snowflake + at 付き古い行
    assert str(old_id) not in store.data["message_ledger"]
    assert "999" not in store.data["message_ledger"]
    assert str(new_id) in store.data["message_ledger"]
    assert f"{old_id}:10" not in store.data["reaction_credits"]
    assert f"{new_id}:10" in store.data["reaction_credits"]
    assert str(old_id) not in store.data["flex_attribution"]
    assert str(new_id) in store.data["flex_attribution"]


def test_undo_after_prune_is_noop(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_LEDGER_KEEP_DAYS", 90)
    store = FanpointStore(tmp_path / "fp.json")
    ref = now()
    old_id = _snowflake_at(ref - timedelta(days=120))
    store.user(1)["total"] = 10
    store.user(1)["balance"] = 10
    store.user(1)["monthly"] = 10
    store.data["message_ledger"][str(old_id)] = {
        "post": {"user_id": 1, "amount": 5},
        "reactions": [],
    }
    store.data["reaction_credits"][f"{old_id}:2"] = {
        "recv": 1,
        "send": 2,
        "owner_id": 1,
        "kind": "info",
    }
    store.save(flush=True)
    prune_point_ledgers(store, keep_days=90, ref=ref)
    undo_message(store, old_id)
    undo_reaction(store, old_id, 2)
    assert store.user(1)["total"] == 10
    assert store.user(1)["balance"] == 10


def test_save_debounce_coalesces_writes(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_SAVE_DEBOUNCE_MS", 80)
    path = tmp_path / "fp.json"
    store = FanpointStore(path)
    store.user(1)["total"] = 1
    store.save()
    store.user(1)["total"] = 2
    store.save()
    store.user(1)["total"] = 3
    store.save()
    # デバウンス中はディスクが最終値でない可能性がある
    time.sleep(0.05)
    store.flush()
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["users"]["1"]["total"] == 3
