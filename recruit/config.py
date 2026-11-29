"""VC マネージャの設定。"""

from __future__ import annotations

import os

from config import RECRUIT_ADMIN_ROLE_IDS, STORAGE_DIR, env_int

PANEL_CHANNEL_ID = env_int("VC_PANEL_CHANNEL_ID", 0)
RECRUIT_CHANNEL_ID = env_int("VC_RECRUIT_CHANNEL_ID", 0)
RECRUIT_OTHER_CHANNEL_ID = env_int("VC_RECRUIT_OTHER_CHANNEL_ID", 0) or RECRUIT_CHANNEL_ID
CREATE_CATEGORY_ID = env_int("VC_CREATE_CATEGORY_ID", 0)
EMPTY_GRACE_SECONDS = max(1, env_int("VC_EMPTY_GRACE_SECONDS", 10))
VACANT_TIMEOUT_SECONDS = max(1, env_int("VC_VACANT_TIMEOUT_SECONDS", 300))
CREATE_COOLDOWN_SECONDS = max(0, env_int("VC_CREATE_COOLDOWN_SECONDS", 30))
# 募集のみの自動終了（秒）。0 以下は自動終了なし
TEXT_RECRUIT_TTL_SECONDS = max(0, env_int("VC_TEXT_RECRUIT_TTL_SECONDS", 21600))
# Discord の VC user_limit は 0（無制限）または 1〜99
MAX_OCCUPANCY = 99
UNLIMITED_OCCUPANCY = 0
DEFAULT_OCCUPANCY = UNLIMITED_OCCUPANCY
# 募集のみ：人数欄が空のときの既定
DEFAULT_TEXT_CAPACITY = 4
ROOM_TITLE_MAX = 24
ROOM_DETAILS_MAX = 200
CHANNEL_NAME_MAX = 100

ROOMS_PATH = STORAGE_DIR / "vc_rooms.json"

OTHER_GAME_KEY = "other"


def _parse_role_channel_map(raw: str | None) -> dict[int, int]:
    """`roleId:channelId` のカンマ区切り。"""
    if not raw or not str(raw).strip():
        return {}
    out: dict[int, int] = {}
    for part in str(raw).split(","):
        part = part.strip()
        if not part or ":" not in part:
            continue
        left, right = part.split(":", 1)
        try:
            out[int(left.strip())] = int(right.strip())
        except ValueError:
            continue
    return out


# 当面未使用（VC_SPEC: ゲーム別 #募集 は非目標）。共通ボードのみ
RECRUIT_CHANNELS: dict[int, int] = _parse_role_channel_map(os.getenv("VC_RECRUIT_CHANNELS"))
