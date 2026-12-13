"""本番切替一回限りジョブ。"""

from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path

from fanpoint import config as cfg
from fanpoint import launch_cutover
from fanpoint import points
from fanpoint.storage import FanpointStore
from fanpoint.timeutil import tz


def test_parse_launch_at(monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_LAUNCH_AT", "2026-12-31T23:59")
    dt = launch_cutover.parse_launch_at()
    assert dt is not None
    assert dt.year == 2026 and dt.month == 12 and dt.day == 31
    assert dt.hour == 23 and dt.minute == 59
    assert dt.tzinfo is not None

    monkeypatch.setattr(cfg, "FANPOINT_LAUNCH_AT", "")
    assert launch_cutover.parse_launch_at() is None

    monkeypatch.setattr(cfg, "FANPOINT_LAUNCH_AT", "not-a-date")
    assert launch_cutover.parse_launch_at() is None


def test_is_launch_due_and_flag(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_LAUNCH_AT", "2026-12-31T23:59")
    store = FanpointStore(tmp_path / "fp.json")
    before = datetime(2026, 12, 31, 23, 58, tzinfo=tz())
    after = datetime(2026, 12, 31, 23, 59, tzinfo=tz())
    assert launch_cutover.is_launch_due(store, at=before) is False
    assert launch_cutover.is_launch_due(store, at=after) is True
    launch_cutover.mark_cutover_done(store)
    assert launch_cutover.is_cutover_done(store) is True
    assert launch_cutover.is_launch_due(store, at=after) is False


def test_run_launch_cutover_resets_once(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    monkeypatch.setattr(cfg, "FANPOINT_LAUNCH_AT", "2020-01-01T00:00")
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    monkeypatch.setattr(cfg, "FANPOINT_INBOX_DIR", inbox)
    monkeypatch.setattr(cfg, "FANPOINT_PET_DIR", tmp_path / "pets")
    monkeypatch.setattr(cfg, "FANPOINT_ART_DIR", tmp_path / "arts")
    (tmp_path / "pets").mkdir()
    (tmp_path / "arts").mkdir()

    store = FanpointStore(tmp_path / "fp.json")
    points.add_points(store, 99, 50, reason="t")

    hist = {"n": 0}
    refresh = {"n": 0}

    async def _hist() -> None:
        hist["n"] += 1

    async def _ref() -> None:
        refresh["n"] += 1

    async def _run() -> None:
        r1 = await launch_cutover.run_launch_cutover(
            store,
            post_history=_hist,
            refresh_panels=_ref,
            force=True,
        )
        assert r1.ran is True
        assert hist["n"] == 1
        assert refresh["n"] == 1
        assert launch_cutover.is_cutover_done(store)
        _m, earned, bal = points.balances(store, 99)
        assert earned == 0 and bal == 0

        r2 = await launch_cutover.run_launch_cutover(
            store,
            post_history=_hist,
            refresh_panels=_ref,
            force=False,
        )
        assert r2.ran is False
        assert r2.reason == "already_done"
        assert hist["n"] == 1

    asyncio.run(_run())
