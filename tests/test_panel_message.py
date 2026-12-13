"""LayoutView パネル edit／再投稿。"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import discord

from fanpoint.panel_message import edit_or_repost_layout


def test_edit_or_repost_prefers_edit() -> None:
    async def _run() -> None:
        channel = MagicMock(spec=discord.TextChannel)
        channel.id = 1
        old = MagicMock(spec=discord.Message)
        old.id = 10
        old.edit = AsyncMock()
        channel.fetch_message = AsyncMock(return_value=old)
        channel.send = AsyncMock()
        view = MagicMock(spec=discord.ui.LayoutView)

        sent = await edit_or_repost_layout(channel, old_message_id=10, view=view)
        assert sent is old
        old.edit.assert_awaited_once_with(view=view)
        channel.send.assert_not_awaited()

    asyncio.run(_run())


def test_edit_or_repost_falls_back_on_edit_fail() -> None:
    async def _run() -> None:
        channel = MagicMock(spec=discord.TextChannel)
        channel.id = 1
        old = MagicMock(spec=discord.Message)
        old.id = 10
        old.edit = AsyncMock(
            side_effect=discord.HTTPException(MagicMock(status=400), "edit fail")
        )
        old.delete = AsyncMock()
        channel.fetch_message = AsyncMock(return_value=old)
        new_msg = MagicMock(spec=discord.Message)
        new_msg.id = 20
        channel.send = AsyncMock(return_value=new_msg)
        view = MagicMock(spec=discord.ui.LayoutView)

        sent = await edit_or_repost_layout(channel, old_message_id=10, view=view)
        assert sent is new_msg
        channel.send.assert_awaited_once_with(view=view)
        old.delete.assert_awaited_once()

    asyncio.run(_run())


def test_edit_or_repost_reposts_when_disabled_mismatch() -> None:
    async def _run() -> None:
        channel = MagicMock(spec=discord.TextChannel)
        channel.id = 1
        old = MagicMock(spec=discord.Message)
        old.id = 10
        old.edit = AsyncMock()
        old.delete = AsyncMock()
        # edit 後も古い disabled のまま
        btn = MagicMock()
        btn.custom_id = "shop:pet"
        btn.disabled = False
        btn.children = None
        old.components = [MagicMock(children=[btn])]
        channel.fetch_message = AsyncMock(return_value=old)
        new_msg = MagicMock(spec=discord.Message)
        new_msg.id = 20
        channel.send = AsyncMock(return_value=new_msg)
        view = MagicMock(spec=discord.ui.LayoutView)

        sent = await edit_or_repost_layout(
            channel,
            old_message_id=10,
            view=view,
            expect_disabled={"shop:pet": True},
        )
        assert sent is new_msg
        channel.send.assert_awaited_once_with(view=view)
        old.delete.assert_awaited_once()

    asyncio.run(_run())


def test_edit_or_repost_sends_when_missing() -> None:
    async def _run() -> None:
        channel = MagicMock(spec=discord.TextChannel)
        channel.id = 1
        channel.fetch_message = AsyncMock(
            side_effect=discord.NotFound(MagicMock(status=404), "gone")
        )
        new_msg = MagicMock(spec=discord.Message)
        new_msg.id = 30
        channel.send = AsyncMock(return_value=new_msg)
        view = MagicMock(spec=discord.ui.LayoutView)

        sent = await edit_or_repost_layout(channel, old_message_id=99, view=view)
        assert sent is new_msg
        channel.send.assert_awaited_once_with(view=view)

    asyncio.run(_run())


def test_edit_or_repost_embed_prefers_edit_and_clears_extras() -> None:
    from fanpoint.panel_message import edit_or_repost_embed

    async def _run() -> None:
        channel = MagicMock(spec=discord.TextChannel)
        channel.id = 1
        keep = MagicMock(spec=discord.Message)
        keep.id = 10
        keep.pinned = False
        keep.edit = AsyncMock()
        extra = MagicMock(spec=discord.Message)
        extra.id = 11
        extra.pinned = False
        extra.delete = AsyncMock()
        channel.send = AsyncMock()
        embed = MagicMock(spec=discord.Embed)
        view = MagicMock(spec=discord.ui.View)

        sent = await edit_or_repost_embed(
            channel,
            candidates=[keep, extra],
            embed=embed,
            view=view,
        )
        assert sent is keep
        keep.edit.assert_awaited_once_with(embed=embed, view=view)
        extra.delete.assert_awaited_once()
        channel.send.assert_not_awaited()

    asyncio.run(_run())
