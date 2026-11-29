"""囲い隊ポイントの JSON 永続化。"""

from __future__ import annotations

import json
import threading
from copy import deepcopy
from typing import Any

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
        self.load()

    def load(self) -> None:
        with _lock:
            if not self.path.exists():
                self._data = _default_data()
                self.save()
                return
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
            except Exception:
                logger.exception("fanpoint.json の読み込みに失敗した。空データで続行する code=FP-STORE-01")
                self._data = _default_data()

    def save(self) -> None:
        with _lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")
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
