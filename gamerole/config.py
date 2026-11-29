"""やってるゲーム用の環境変数。"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from config import GAMEROLE_ENABLED, STORAGE_DIR, env_int

GAMEROLE_CHANNEL_ID = env_int("GAMEROLE_CHANNEL_ID", 0) or None
GAMEROLE_STORAGE_PATH = Path(
    os.getenv("GAMEROLE_STORAGE_PATH") or (STORAGE_DIR / "gamerole.json")
)

# カスタム <:name:id> / <a:name:id> または Unicode 絵文字
_ITEM_RE = re.compile(
    r"^(?P<emoji><a?:\w+:\d+>|[^,:]+)"
    r":(?P<role>\d+)"
    r":(?P<label>[^,:]+)"
    r"(?P<vis>(?::\d+)*)$"
)


def _parse_id_list(raw: str | None) -> frozenset[int]:
    if not raw or not str(raw).strip():
        return frozenset()
    out: list[int] = []
    for part in str(raw).split(","):
        part = part.strip()
        if not part:
            continue
        try:
            out.append(int(part))
        except ValueError:
            continue
    return frozenset(out)


GAMEROLE_ADMIN_ROLE_IDS = _parse_id_list(os.getenv("GAMEROLE_ADMIN_ROLE_IDS"))


@dataclass(frozen=True)
class GameItem:
    emoji: str
    role_id: int
    label: str
    visibility_ids: tuple[int, ...]


def parse_items(raw: str | None = None) -> tuple[GameItem, ...]:
    """`emoji:roleId:label[:visId…]` のカンマ区切り。

    カスタム絵文字は `<:name:id>` または `<a:name:id>`（アニメ）。
    """
    text = raw if raw is not None else os.getenv("GAMEROLE_ITEMS")
    if not text or not str(text).strip():
        return ()
    out: list[GameItem] = []
    for part in str(text).split(","):
        part = part.strip()
        if not part:
            continue
        m = _ITEM_RE.match(part)
        if not m:
            continue
        emoji = m.group("emoji").strip()
        label = m.group("label").strip()
        if not emoji or not label:
            continue
        try:
            role_id = int(m.group("role"))
        except ValueError:
            continue
        vis: list[int] = []
        for v in (m.group("vis") or "").split(":"):
            v = v.strip()
            if not v:
                continue
            try:
                vis.append(int(v))
            except ValueError:
                continue
        out.append(GameItem(emoji=emoji, role_id=role_id, label=label, visibility_ids=tuple(vis)))
    return tuple(out)


GAMEROLE_ITEMS = parse_items()
