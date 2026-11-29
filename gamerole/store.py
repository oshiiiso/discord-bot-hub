"""パネル message id の永続化。"""

from __future__ import annotations

import json
import threading
from copy import deepcopy
from typing import Any

from gamerole.config import GAMEROLE_STORAGE_PATH
from logging_config import get_logger

logger = get_logger(__name__)

_lock = threading.RLock()
_EMPTY: dict[str, Any] = {"panel_message_id": None, "panel_channel_id": None}


class GameroleStore:
    def __init__(self, path=GAMEROLE_STORAGE_PATH) -> None:
        self.path = path
        self._data = deepcopy(_EMPTY)
        self.load()

    def load(self) -> None:
        with _lock:
            if not self.path.exists():
                self._data = deepcopy(_EMPTY)
                return
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    raise ValueError("root not dict")
                data = deepcopy(_EMPTY)
                data.update(raw)
                self._data = data
            except Exception:
                logger.exception("gamerole.json の読み込みに失敗しました code=GR-STORE-01")
                self._data = deepcopy(_EMPTY)

    def save(self) -> None:
        with _lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.path)

    @property
    def data(self) -> dict[str, Any]:
        return self._data

    def panel_message_id(self) -> int | None:
        raw = self._data.get("panel_message_id")
        try:
            return int(raw) if raw is not None else None
        except (TypeError, ValueError):
            return None

    def set_panel(self, *, message_id: int, channel_id: int) -> None:
        self._data["panel_message_id"] = int(message_id)
        self._data["panel_channel_id"] = int(channel_id)
        self.save()


_store: GameroleStore | None = None


def get_store() -> GameroleStore:
    global _store
    if _store is None:
        _store = GameroleStore()
    return _store


def reset_store_for_tests(path) -> GameroleStore:
    global _store
    _store = GameroleStore(path)
    return _store
