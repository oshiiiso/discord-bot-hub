"""囲い隊ポイントの JSON 永続化。"""

from __future__ import annotations

import asyncio
import json
import threading
from copy import deepcopy
from typing import Any

from fanpoint import config as cfg
from fanpoint.config import FANPOINT_STORAGE_PATH
from logging_config import get_logger

logger = get_logger(__name__)

_lock = threading.RLock()

_EMPTY: dict[str, Any] = {
    "users": {},
    "message_ledger": {},
    "reaction_credits": {},
    "flex_attribution": {},
    "poll_pool": [],
    "poll_seeded": False,
    "active_poll": None,
    "panels": {},
    "vc_join_started": {},
    "monthly_archives": {},
    "history_posted": [],
    "color_migrated": False,
}


def _default_data() -> dict[str, Any]:
    return deepcopy(_EMPTY)


class FanpointStore:
    def __init__(self, path=FANPOINT_STORAGE_PATH) -> None:
        self.path = path
        self._data = _default_data()
        self._dirty = False
        self._timer: threading.Timer | None = None
        self._async_handle: asyncio.TimerHandle | None = None
        self.load()

    def load(self) -> None:
        with _lock:
            self._cancel_scheduled_unlocked()
            if not self.path.exists():
                self._data = _default_data()
                snapshot = deepcopy(self._data)
                self._dirty = False
            else:
                try:
                    raw = json.loads(self.path.read_text(encoding="utf-8"))
                    if not isinstance(raw, dict):
                        raise ValueError("root not dict")
                    data = _default_data()
                    data.update(raw)
                    for key in _EMPTY:
                        if key not in data:
                            data[key] = deepcopy(_EMPTY[key])
                    self._data = data
                    self._dirty = False
                    return
                except Exception:
                    logger.exception(
                        "fanpoint.json の読み込みに失敗した。空データで続行する code=FP-STORE-01"
                    )
                    self._data = _default_data()
                    self._dirty = False
                    return
        # 新規ファイルのみ即書き
        self._write_snapshot(snapshot)

    def save(self, *, flush: bool = False) -> None:
        """変更を永続化。既定はデバウンス。課金・管理・終了時は flush=True。"""
        snapshot: dict[str, Any] | None = None
        with _lock:
            self._dirty = True
            delay_ms = max(0, int(cfg.FANPOINT_SAVE_DEBOUNCE_MS))
            if flush or delay_ms <= 0:
                self._cancel_scheduled_unlocked()
                snapshot = deepcopy(self._data)
                self._dirty = False
            else:
                self._schedule_debounce_unlocked(delay_ms / 1000.0)
        if snapshot is not None:
            self._write_snapshot(snapshot)

    def flush(self) -> None:
        """未保存の変更があれば即ディスクへ書く。"""
        snapshot: dict[str, Any] | None = None
        with _lock:
            self._cancel_scheduled_unlocked()
            if not self._dirty:
                return
            snapshot = deepcopy(self._data)
            self._dirty = False
        if snapshot is not None:
            self._write_snapshot(snapshot)

    def _schedule_debounce_unlocked(self, delay_sec: float) -> None:
        self._cancel_scheduled_unlocked()
        # 本番の加点はイベントループ上。同スレッドなら dumps 中に dict を触られない
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        if loop is not None:

            def _fire() -> None:
                self._async_handle = None
                try:
                    self.flush()
                except Exception:
                    logger.exception(
                        "fanpoint.json の遅延保存に失敗しました code=FP-STORE-02"
                    )

            self._async_handle = loop.call_later(delay_sec, _fire)
            return

        def _thread_fire() -> None:
            try:
                self.flush()
            except Exception:
                logger.exception(
                    "fanpoint.json の遅延保存に失敗しました code=FP-STORE-02"
                )

        timer = threading.Timer(delay_sec, _thread_fire)
        timer.daemon = True
        self._timer = timer
        timer.start()

    def _cancel_scheduled_unlocked(self) -> None:
        if self._async_handle is not None:
            self._async_handle.cancel()
            self._async_handle = None
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _write_snapshot(self, snapshot: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(snapshot, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(self.path)

    @property
    def data(self) -> dict[str, Any]:
        return self._data

    def user(self, user_id: int) -> dict[str, Any]:
        key = str(user_id)
        users = self._data.setdefault("users", {})
        if key not in users:
            users[key] = {
                "monthly": 0,
                "total": 0,
                "balance": 0,
                "monthly_month": "",
                "omikuji_day": "",
                "omikuji_pts": 0,
                "question_used_free": False,
                "question_last_at": "",
                "daily": {},
                "colors_owned": [],
                "color_equipped": None,
                "titles_owned": [],
                "title_temps": {},
                "title_equipped": None,
                "title_equipped_kind": None,
                "title_restore_perm": None,
                "pets_owned": [],
            }
        return users[key]


_store: FanpointStore | None = None


def get_store() -> FanpointStore:
    global _store
    if _store is None:
        _store = FanpointStore()
    return _store
