"""常設パネルの編集／再投稿。"""

from __future__ import annotations

from collections.abc import Mapping

import discord

from logging_config import get_logger

logger = get_logger(__name__)


def collect_button_disabled(message: discord.Message) -> dict[str, bool]:
    """メッセージ上のボタン custom_id → disabled。"""
    out: dict[str, bool] = {}

    def walk(node: object) -> None:
        children = getattr(node, "children", None)
        if children:
            for child in children:
                walk(child)
        cid = getattr(node, "custom_id", None)
        if cid is not None and hasattr(node, "disabled"):
            out[str(cid)] = bool(getattr(node, "disabled"))

    for comp in message.components or []:
        walk(comp)
    return out


def disabled_matches(
    message: discord.Message,
    expected: Mapping[str, bool],
) -> bool:
    """expected のキーがすべて一致するか。キーが読めない場合は False（再投稿へ）。"""
    if not expected:
        return True
    actual = collect_button_disabled(message)
    for cid, want in expected.items():
        if cid not in actual:
            return False
        if bool(actual[cid]) != bool(want):
            return False
    return True


async def edit_or_repost_layout(
    channel: discord.TextChannel,
    *,
    old_message_id: int | None,
    view: discord.ui.LayoutView,
    expect_disabled: Mapping[str, bool] | None = None,
) -> discord.Message:
    """既存パネルがあれば edit。失敗／disabled不一致なら再投稿し旧を削除。"""
    old: discord.Message | None = None
    if old_message_id:
        try:
            old = await channel.fetch_message(int(old_message_id))
        except discord.HTTPException:
            old = None

    if old is not None:
        try:
            await old.edit(view=view)
            if expect_disabled:
                try:
                    fresh = await channel.fetch_message(old.id)
                except discord.HTTPException:
                    fresh = old
                if disabled_matches(fresh, expect_disabled):
                    return old
                logger.info(
                    "LayoutView disabled不一致 → 再投稿 channel=%s old=%s",
                    channel.id,
                    old.id,
                )
            else:
                return old
        except discord.HTTPException:
            logger.info(
                "LayoutView edit失敗 → 再投稿 channel=%s old=%s",
                channel.id,
                old.id,
                exc_info=True,
            )

    sent = await channel.send(view=view)
    if old is not None:
        try:
            await old.delete()
        except discord.HTTPException:
            logger.debug(
                "旧パネル削除をスキップ channel=%s old=%s",
                channel.id,
                old.id,
                exc_info=True,
            )
    return sent


async def edit_or_repost_embed(
    channel: discord.TextChannel,
    *,
    candidates: list[discord.Message],
    embed: discord.Embed,
    view: discord.ui.View,
) -> discord.Message:
    """Embed＋View パネル。先頭候補を edit、残りは削除。edit 失敗時は全削除して再投稿。"""
    keep: discord.Message | None = candidates[0] if candidates else None
    extras = candidates[1:] if len(candidates) > 1 else []

    async def _delete_many(msgs: list[discord.Message]) -> None:
        for m in msgs:
            try:
                if m.pinned:
                    await m.unpin()
            except discord.HTTPException:
                pass
            try:
                await m.delete()
            except discord.HTTPException:
                logger.debug(
                    "旧パネル削除をスキップ channel=%s old=%s",
                    channel.id,
                    m.id,
                    exc_info=True,
                )

    if keep is not None:
        try:
            if keep.pinned:
                try:
                    await keep.unpin()
                except discord.HTTPException:
                    pass
            await keep.edit(embed=embed, view=view)
            await _delete_many(extras)
            return keep
        except discord.HTTPException:
            logger.info(
                "Embedパネル edit失敗 → 再投稿 channel=%s old=%s",
                channel.id,
                keep.id,
                exc_info=True,
            )
            await _delete_many([keep, *extras])
    elif extras:
        await _delete_many(extras)

    return await channel.send(embed=embed, view=view)
