"""ガチャ演出（抽選中テキスト＋裏読み込み＋同一ユーザーロック）。"""

from __future__ import annotations

import asyncio
from io import BytesIO
from pathlib import Path

import discord

from fanpoint import messages as msg
from replies import edit_original

# 種別ごと。プロセス内メモリ（CD と同じ）
_rolling: set[tuple[str, int]] = set()

# 中間 edit の間隔（最大2回）。体感用の短め
_STEP_SEC = 0.55


def try_begin_roll(kind: str, user_id: int) -> bool:
    key = (kind, int(user_id))
    if key in _rolling:
        return False
    _rolling.add(key)
    return True


def end_roll(kind: str, user_id: int) -> None:
    _rolling.discard((kind, int(user_id)))


def clear_roll_for_user(kind: str, user_id: int) -> None:
    end_roll(kind, user_id)


def clear_all_rolls() -> None:
    _rolling.clear()


async def _read_file_bytes(path: Path) -> bytes:
    return await asyncio.to_thread(path.read_bytes)


async def play_gacha_fx(
    interaction: discord.Interaction,
    *,
    kind: str,
    rolling_1: str,
    rolling_2: str,
    result_content: str,
    image_path: Path,
    filename: str,
    image_bytes: bytes | None = None,
) -> None:
    """減算済みのあとに呼ぶ。同一 ephemeral を中間最大2回 edit → 画像付き結果。"""
    await edit_original(interaction, content=rolling_1)
    await asyncio.sleep(_STEP_SEC)
    await edit_original(interaction, content=rolling_2)
    data = image_bytes if image_bytes is not None else await _read_file_bytes(image_path)
    await asyncio.sleep(0.15)
    await edit_original(
        interaction,
        content=result_content,
        attachments=[discord.File(BytesIO(data), filename=filename)],
        persist=True,
    )


def busy_message(kind: str) -> str:
    if kind == "art":
        return msg.MSG_ART_GACHA_BUSY
    return msg.MSG_PET_GACHA_BUSY
