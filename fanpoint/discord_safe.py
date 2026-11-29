"""Discord API の想定内失敗（メッセージ消失など）のログ。"""

from __future__ import annotations

import discord
from logging import Logger


def log_message_gone_or_http(
    log: Logger,
    exc: BaseException,
    *,
    gone: str,
    other: str,
) -> None:
    """fetch/edit/delete でメッセージが無いのは info、他の HTTP は warning（スタックなし）。"""
    if isinstance(exc, discord.NotFound):
        log.info(gone)
        return
    if isinstance(exc, discord.HTTPException):
        log.warning("%s: %s", other, exc)
        return
    log.exception(other)
