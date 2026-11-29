"""Discordへの表示関連（Embed生成）を担当するモジュール。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import discord

from . import messages as msg
from .config import CHECK_INTERVAL_HOURS
from .freshness import format_added_date, is_within_new_window
from .scraper import translate_expiry
from fanpoint.timeutil import parse_iso


def create_list_embed(game_name: str, current_codes: dict[str, Any], config: dict) -> discord.Embed:
    embed = discord.Embed(
        title=f"【{game_name}】現在有効な交換コード一覧",
        color=config["color"],
    )
    now = datetime.now()
    footer_prefix = f"最終確認: {now:%Y-%m-%d %H:%M} ｜ {CHECK_INTERVAL_HOURS}時間ごとに自動更新中"

    if not current_codes:
        embed.description = "現在、有効な交換コードはありません。"
        embed.set_footer(text=footer_prefix)
        embed.timestamp = now
        return embed

    show_reward = config.get("show_reward", False)

    lines: list[str] = []
    for code, info in current_codes.items():
        row = info if isinstance(info, dict) else {}
        expiry_jp = translate_expiry(row.get("expiry", "不明"))
        rewards = row.get("reward", "")
        first_seen = row.get("first_seen")
        show_new = is_within_new_window(str(first_seen) if first_seen else None)

        if config.get("redeem_url"):
            link = f"{config['redeem_url']}{code}"
            link_part = f"[🔗 入力する]({link})"
        else:
            link_part = "🎮 ゲーム内で入力"

        bullet = msg.MSG_NEW_ICON if show_new else "🔸"
        block = f"{bullet} **`{code}`**\n{link_part}　|　⏳ {expiry_jp}"
        if show_new:
            seen_dt = parse_iso(str(first_seen))
            if seen_dt is not None:
                block += "\n" + msg.MSG_NEW_ADDED.format(date=format_added_date(seen_dt))
        if show_reward and rewards:
            block += f"\n🎉 {rewards}"
        lines.append(block)

    current_chunk = ""
    for line in lines:
        addition = line + "\n\n"
        if len(current_chunk) + len(addition) > 1024:
            embed.add_field(name="\u200b", value=current_chunk, inline=False)
            current_chunk = ""
        current_chunk += addition
    if current_chunk:
        embed.add_field(name="\u200b", value=current_chunk, inline=False)

    embed.set_footer(text=f"合計 {len(current_codes)} 件 ｜ {footer_prefix}")
    embed.timestamp = now
    return embed
