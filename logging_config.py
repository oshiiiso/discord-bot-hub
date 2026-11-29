"""アプリログ設定。日時は HUB_TZ（既定 JST）。"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import logging
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from config import HUB_TZ, LOG_DIR, LOG_LEVEL, LOG_RETENTION_DAYS

LOG_FILENAME_PATTERN = re.compile(r"^\d{8}\.log$")
_JST_FALLBACK = timezone(timedelta(hours=9), name="JST")

_NOISY_LOGGER_NAMES = (
    "aiohttp",
    "aiohttp.access",
    "asyncio",
    "discord",
    "urllib3",
)


def _hub_tz():
    try:
        return ZoneInfo(HUB_TZ)
    except Exception:
        return _JST_FALLBACK


def _now_hub() -> datetime:
    return datetime.now(_hub_tz())


def format_log_timestamp(dt: datetime | None = None) -> str:
    """ログ用: yyyy/M/d HH:mm:ss（月日はゼロ埋めなし）。"""
    when = dt or _now_hub()
    if when.tzinfo is None:
        when = when.replace(tzinfo=_hub_tz())
    else:
        when = when.astimezone(_hub_tz())
    return f"{when.year}/{when.month}/{when.day} {when.hour:02d}:{when.minute:02d}:{when.second:02d}"


class HubLogFormatter(logging.Formatter):
    """HUB_TZ の絶対時刻で出す。"""

    def formatTime(self, record: logging.LogRecord, datefmt: str | None = None) -> str:
        dt = datetime.fromtimestamp(record.created, tz=_hub_tz())
        return format_log_timestamp(dt)


def _suppress_noisy_loggers() -> None:
    """discord などの DEBUG を落とす。"""
    for name in _NOISY_LOGGER_NAMES:
        logging.getLogger(name).setLevel(logging.WARNING)


def _cleanup_old_logs(retention_days: int, *, today: date) -> None:
    """期限切れの logs/yyyymmdd.log を消す（日付は HUB_TZ）。"""
    if not LOG_DIR.exists():
        return

    threshold = today - timedelta(days=retention_days)

    for log_file in LOG_DIR.glob("*.log"):
        if not LOG_FILENAME_PATTERN.match(log_file.name):
            continue

        file_date = datetime.strptime(log_file.stem, "%Y%m%d").date()
        if file_date < threshold:
            try:
                log_file.unlink()
            except OSError as e:
                logging.getLogger(__name__).warning(
                    "古いログファイルの削除に失敗しました path=%s err=%s",
                    log_file,
                    e,
                )


class DailyFileHandler(logging.Handler):
    """日付ごとに logs/yyyymmdd.log へ出す（日付は HUB_TZ）。"""

    def __init__(self, formatter: logging.Formatter, log_dir: Path):
        super().__init__()
        self.setFormatter(formatter)
        self._log_dir = log_dir
        self._current_date: date | None = None
        self._file_handler: logging.FileHandler | None = None
        self._rotate_if_needed()

    def _rotate_if_needed(self) -> None:
        today = _now_hub().date()
        if today == self._current_date:
            return

        if self._file_handler is not None:
            self._file_handler.close()

        self._log_dir.mkdir(parents=True, exist_ok=True)
        log_file = self._log_dir / f"{today:%Y%m%d}.log"

        self._file_handler = logging.FileHandler(log_file, encoding="utf-8")
        self._file_handler.setFormatter(self.formatter)
        self._current_date = today

        _cleanup_old_logs(LOG_RETENTION_DAYS, today=today)

    def emit(self, record: logging.LogRecord) -> None:
        self._rotate_if_needed()
        if self._file_handler is not None:
            self._file_handler.emit(record)


def setup_logging() -> None:
    root_logger = logging.getLogger()
    if root_logger.handlers:
        return

    formatter = HubLogFormatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)-20s | %(message)s",
    )

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    daily_file_handler = DailyFileHandler(formatter, LOG_DIR)

    root_logger.setLevel(LOG_LEVEL)
    root_logger.addHandler(console_handler)
    root_logger.addHandler(daily_file_handler)
    _suppress_noisy_loggers()


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
