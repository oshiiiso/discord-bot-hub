"""環境変数と、Bot 全体で共有する定数。"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

try:
    load_dotenv()
except UnicodeDecodeError as e:
    raise RuntimeError(
        ".env ファイルの文字コードがUTF-8ではありません。"
        "エディタで開いてUTF-8(BOMなし)で保存し直してください。"
        f"(詳細: {e})"
    ) from e

def env_int(name: str, default: int) -> int:
    """整数の環境変数を読む。空・不正なら default。"""
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return default
    try:
        return int(str(raw).strip())
    except ValueError:
        return default


def env_flag(name: str, default: bool = False) -> bool:
    """`1` でオン。未設定・他は default（既定オフ）。"""
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return default
    return str(raw).strip() == "1"


def _parse_id_list(raw: str | None) -> tuple[int, ...]:
    if not raw or not str(raw).strip():
        return ()
    out: list[int] = []
    for part in str(raw).split(","):
        part = part.strip()
        if not part:
            continue
        try:
            out.append(int(part))
        except ValueError:
            continue
    return tuple(out)


_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
STORAGE_DIR = BASE_DIR / "storage"
LOG_DIR = BASE_DIR / "logs"

DISCORD_BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN")
GUILD_ID = env_int("GUILD_ID", 0) or None
LOG_LEVEL = (os.getenv("LOG_LEVEL") or "INFO").strip().upper()
if LOG_LEVEL not in _LOG_LEVELS:
    LOG_LEVEL = "INFO"
LOG_RETENTION_DAYS = max(1, env_int("LOG_RETENTION_DAYS", 30))

BOT_DISPLAY_NAME = "おしーそBot"

# hub 全体
HUB_TZ = (os.getenv("HUB_TZ") or "Asia/Tokyo").strip() or "Asia/Tokyo"
HUB_ADMIN_ROLE_IDS = frozenset(_parse_id_list(os.getenv("HUB_ADMIN_ROLE_IDS")))
HUB_SENIOR_ROLE_IDS = frozenset(_parse_id_list(os.getenv("HUB_SENIOR_ROLE_IDS")))
HUB_ALLOW_DEBUG = env_flag("HUB_ALLOW_DEBUG")

# 機能スイッチ（未設定＝オフ。OFF の Cog はロードしない）
FANCODE_ENABLED = env_flag("FANCODE_ENABLED")
BUILDCARD_ENABLED = env_flag("BUILDCARD_ENABLED")
RECRUIT_ENABLED = env_flag("RECRUIT_ENABLED")
FANPOINT_ENABLED = env_flag("FANPOINT_ENABLED")
GAMEROLE_ENABLED = env_flag("GAMEROLE_ENABLED")

# 機能別スタッフ（任意。空＝HUB 通常管理のみ。上位・危険操作は常に HUB_SENIOR）
FANCODE_ADMIN_ROLE_IDS = frozenset(_parse_id_list(os.getenv("FANCODE_ADMIN_ROLE_IDS")))
BUILDCARD_ADMIN_ROLE_IDS = frozenset(_parse_id_list(os.getenv("BUILDCARD_ADMIN_ROLE_IDS")))
RECRUIT_ADMIN_ROLE_IDS = frozenset(_parse_id_list(os.getenv("RECRUIT_ADMIN_ROLE_IDS")))
FANPOINT_ADMIN_ROLE_IDS = frozenset(_parse_id_list(os.getenv("FANPOINT_ADMIN_ROLE_IDS")))
# GAMEROLE_ADMIN_ROLE_IDS は gamerole.config

# BuildCard
CHANNEL_ID = env_int("BUILDCARD_CHANNEL_ID", 0)
ENKA_ASSET_RETENTION_DAYS = max(0, env_int("ENKA_ASSET_RETENTION_DAYS", 30))
CHARACTER_LEARN_HOURS = max(0, env_int("CHARACTER_LEARN_HOURS", 24))
VIEW_TIMEOUT_SECONDS = 900
EPHEMERAL_DELETE_SECONDS = max(0, env_int("EPHEMERAL_DELETE_SECONDS", 10))
ENKA_CACHE_SECONDS_FALLBACK = 300
START_BUTTON_CUSTOM_ID = "buildcard:start"
# 自慢共有先（空なら生成CHと同じカテゴリの flex を自動選択）
BUILDCARD_FLEX_SHARE_CHANNEL_ID = env_int("BUILDCARD_FLEX_SHARE_CHANNEL_ID", 0)
# 自慢共有クールダウン（同一カード／ユーザー全体。両方空くまで不可）
BUILDCARD_FLEX_SHARE_CARD_SECONDS = max(0, env_int("BUILDCARD_FLEX_SHARE_CARD_SECONDS", 600))
BUILDCARD_FLEX_SHARE_USER_SECONDS = max(0, env_int("BUILDCARD_FLEX_SHARE_USER_SECONDS", 60))

MSG_TOKEN_MISSING = "DISCORD_BOT_TOKEN が .env に設定されていません。"
MSG_MISSING_PERMISSIONS = "このコマンドを実行する権限がないよ"
MSG_COMMAND_ERROR = (
    "うまくいかなかったみたい…ちょっと待って、もう一度試してみてね。\n"
    "直らないときは、このコードを管理者に教えてね。\n"
    "エラーコード: `HUB-CMD-01`"
)
MSG_NICK_FAILED = "サーバーニックネームを {name} にできなかったよ"
MSG_WORKING = "操作中"

def build_cog_extensions(
    *,
    fancode: bool = FANCODE_ENABLED,
    buildcard: bool = BUILDCARD_ENABLED,
    recruit: bool = RECRUIT_ENABLED,
    fanpoint: bool = FANPOINT_ENABLED,
    gamerole: bool = GAMEROLE_ENABLED,
) -> tuple[str, ...]:
    """ENABLE がオンの Cog ＋常時 hub。"""
    enabled = tuple(
        ext
        for flag, ext in (
            (fancode, "cogs.fancode"),
            (buildcard, "cogs.buildcard"),
            (recruit, "cogs.recruit"),
            (fanpoint, "cogs.fanpoint"),
            (gamerole, "cogs.gamerole"),
        )
        if flag
    )
    return ("cogs.hub",) + enabled


COG_EXTENSIONS = build_cog_extensions()

DATA_DIR.mkdir(parents=True, exist_ok=True)
STORAGE_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)
