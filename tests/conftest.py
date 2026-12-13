"""テスト共通: fanpoint.json は即時保存（デバウンス無効）。"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _fanpoint_save_immediate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("fanpoint.config.FANPOINT_SAVE_DEBOUNCE_MS", 0)
