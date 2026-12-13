"""在庫残りわずか通知（エッジ発火）。"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import discord

from fanpoint import messages as msg
from fanpoint.stock_alerts import check_and_notify_stock


def test_stock_alert_fires_once_then_recovers() -> None:
    async def _run() -> None:
        store = MagicMock()
        store.data = {"ops_stock_alerts": {}}
        store.save = MagicMock()

        channel = MagicMock(spec=discord.TextChannel)
        channel.send = AsyncMock()
        bot = MagicMock()
        bot.get_channel = MagicMock(return_value=channel)

        with (
            patch("fanpoint.stock_alerts.get_store", return_value=store),
            patch("fanpoint.stock_alerts._ops_channel_id", return_value=1),
            patch("fanpoint.stock_alerts._threshold", return_value=3),
            patch("fanpoint.stock_alerts.pets.waiting_entries", return_value=[1, 2]),
            patch("fanpoint.stock_alerts.arts.waiting_entries", return_value=[9] * 10),
            patch("fanpoint.stock_alerts.polls.pool_count", return_value=10),
            patch(
                "fanpoint.stock_alerts.log_missing_channel_perms",
                return_value=True,
            ),
        ):
            await check_and_notify_stock(bot)
            await check_and_notify_stock(bot)

        assert channel.send.await_count == 1
        body = channel.send.await_args.args[0]
        assert msg.MSG_STOCK_LABEL_PET_WAITING in body
        assert store.data["ops_stock_alerts"]["pet_waiting"] is True

        channel.send.reset_mock()
        with (
            patch("fanpoint.stock_alerts.get_store", return_value=store),
            patch("fanpoint.stock_alerts._ops_channel_id", return_value=1),
            patch("fanpoint.stock_alerts._threshold", return_value=3),
            patch(
                "fanpoint.stock_alerts.pets.waiting_entries",
                return_value=[1] * 5,
            ),
            patch("fanpoint.stock_alerts.arts.waiting_entries", return_value=[9] * 10),
            patch("fanpoint.stock_alerts.polls.pool_count", return_value=10),
            patch(
                "fanpoint.stock_alerts.log_missing_channel_perms",
                return_value=True,
            ),
        ):
            await check_and_notify_stock(bot)

        assert channel.send.await_count == 0
        assert store.data["ops_stock_alerts"]["pet_waiting"] is False

    asyncio.run(_run())
