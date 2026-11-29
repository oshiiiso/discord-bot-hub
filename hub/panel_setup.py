"""有効機能のパネル一括設置（`/hub setup`）。"""

from __future__ import annotations

from dataclasses import dataclass

import discord

from config import (
    BUILDCARD_ENABLED,
    FANPOINT_ENABLED,
    GAMEROLE_ENABLED,
    RECRUIT_ENABLED,
)


@dataclass(frozen=True)
class SetupResult:
    key: str
    ok: bool
    detail: str


async def run_hub_setup(bot: discord.Client, guild: discord.Guild) -> list[SetupResult]:
    """ロード済み・有効な Cog のパネルを順に設置。"""
    out: list[SetupResult] = []

    async def _run(enabled: bool, key: str, cog_name: str, method: str) -> None:
        if not enabled:
            out.append(SetupResult(key, True, "スキップ（機能オフ）"))
            return
        cog = bot.get_cog(cog_name)
        if cog is None:
            out.append(SetupResult(key, False, "Cog 未ロード"))
            return
        fn = getattr(cog, method, None)
        if fn is None:
            out.append(SetupResult(key, False, "設置メソッド無し"))
            return
        try:
            part = await fn(guild)
        except Exception as e:
            out.append(SetupResult(key, False, f"例外: {type(e).__name__}"))
            return
        if isinstance(part, list):
            out.extend(part)
        elif isinstance(part, SetupResult):
            out.append(part)
        else:
            out.append(SetupResult(key, False, "戻り値不正"))

    await _run(FANPOINT_ENABLED, "fanpoint", "FanpointCog", "install_hub_panels")
    await _run(RECRUIT_ENABLED, "recruit", "RecruitCog", "install_hub_panel")
    await _run(GAMEROLE_ENABLED, "gamerole", "GameroleCog", "install_hub_panel")
    await _run(BUILDCARD_ENABLED, "buildcard", "BuildCog", "install_hub_panel")
    return out


def format_setup_results(results: list[SetupResult], *, max_len: int = 1900) -> str:
    if not results:
        return "完了: 設置対象なし"
    lines = ["完了: パネル一括設置"]
    fails = [r for r in results if not r.ok]
    if fails:
        lines[0] = "不足あり: 一部のパネル設置に失敗"
    for r in results:
        mark = "OK" if r.ok else "失敗"
        lines.append(f"・{mark} {r.key} — {r.detail}")
    text = "\n".join(lines)
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "…"
