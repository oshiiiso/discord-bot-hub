"""ログ時刻フォーマット。"""

from __future__ import annotations

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from logging_config import HubLogFormatter, format_log_timestamp


def test_format_log_timestamp_no_zero_pad_month_day() -> None:
    dt = datetime(2026, 3, 5, 9, 8, 7, tzinfo=ZoneInfo("Asia/Tokyo"))
    assert format_log_timestamp(dt) == "2026/3/5 09:08:07"


def test_hub_log_formatter_uses_hub_style() -> None:
    formatter = HubLogFormatter("%(asctime)s")
    created = datetime(2026, 11, 28, 1, 2, 3, tzinfo=ZoneInfo("Asia/Tokyo")).timestamp()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="x",
        args=(),
        exc_info=None,
    )
    record.created = created
    assert formatter.formatTime(record) == "2026/11/28 01:02:03"
