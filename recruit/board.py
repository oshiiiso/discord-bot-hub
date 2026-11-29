"""ゲーム候補と募集ボード・メンションの解決。"""

from __future__ import annotations

from dataclasses import dataclass

import discord

from gamerole.config import GameItem, parse_items
from recruit.config import OTHER_GAME_KEY, RECRUIT_OTHER_CHANNEL_ID

MODE_VOICE = "voice"
MODE_TEXT = "text"


@dataclass(frozen=True)
class GameChoice:
    """作成フローで選んだゲーム。"""

    key: str
    label: str
    role_id: int | None = None
    emoji: str | None = None


def role_game_key(role_id: int) -> str:
    return f"role:{role_id}"


def parse_game_key(key: str) -> int | None:
    """`role:<id>` ならロール ID。その他・不正は None。"""
    if not key.startswith("role:"):
        return None
    try:
        return int(key.removeprefix("role:"))
    except ValueError:
        return None


def _other_game_emoji() -> str | None:
    """gamerole の「その他ゲーム」絵文字を流用。無ければ None。"""
    fallback: str | None = None
    for item in parse_items():
        if item.label == "その他ゲーム":
            return item.emoji or None
        if fallback is None and item.label.startswith("その他"):
            fallback = item.emoji or None
    return fallback


def _other_game_role_id() -> int | None:
    """gamerole のその他ロール。無ければ None。"""
    for item in parse_items():
        if item.label == "その他ゲーム" or item.label.startswith("その他"):
            return int(item.role_id)
    return None


def other_choice() -> GameChoice:
    return GameChoice(
        key=OTHER_GAME_KEY,
        label="その他",
        role_id=_other_game_role_id(),
        emoji=_other_game_emoji(),
    )


def choices_for_member(member: discord.Member) -> list[GameChoice]:
    """所持ゲームロール＋その他。ロールなしはその他のみ。最大 25。"""
    role_ids = {role.id for role in member.roles}
    out: list[GameChoice] = []
    for item in parse_items():
        if item.role_id not in role_ids:
            continue
        out.append(
            GameChoice(
                key=role_game_key(item.role_id),
                label=item.label,
                role_id=item.role_id,
                emoji=item.emoji or None,
            )
        )
        if len(out) >= 24:
            break
    out.append(other_choice())
    return out


def resolve_option_emoji(
    raw: str | None,
    guild: discord.Guild | None,
) -> discord.Emoji | discord.PartialEmoji | str | None:
    """Select 用絵文字。ギルドに無いカスタムは付けない（送信 400 防止）。"""
    if not raw:
        return None
    try:
        partial = discord.PartialEmoji.from_str(raw)
    except (TypeError, ValueError):
        return raw if len(raw) <= 8 else None
    if partial.id is None:
        name = partial.name or ""
        # パース失敗で raw が name に残ることがある
        if not name or name.startswith("<"):
            return None
        return name
    if guild is None:
        # ギルド照合できないカスタムは Select が 400 になり得るので付けない
        return None
    found = guild.get_emoji(partial.id)
    if found is not None:
        return found
    # このサーバーに無いカスタムは Select 送信が 400 になるので付けない
    return None


def select_options(
    choices: list[GameChoice],
    guild: discord.Guild | None = None,
) -> list[discord.SelectOption]:
    options: list[discord.SelectOption] = []
    for choice in choices:
        options.append(
            discord.SelectOption(
                label=choice.label[:100],
                value=choice.key,
                emoji=resolve_option_emoji(choice.emoji, guild),
            )
        )
    return options


def find_game_item(role_id: int) -> GameItem | None:
    for item in parse_items():
        if item.role_id == role_id:
            return item
    return None


def label_for_game_key(game_key: str) -> str | None:
    if game_key == OTHER_GAME_KEY:
        return other_choice().label
    role_id = parse_game_key(game_key)
    if role_id is None:
        return None
    item = find_game_item(role_id)
    return item.label if item is not None else None


def resolve_board_channel(guild: discord.Guild) -> discord.TextChannel | None:
    """当面の投稿先は共通の募集ボードのみ。"""
    return _text_channel(guild, RECRUIT_OTHER_CHANNEL_ID)


def role_id_for_game_key(game_key: str) -> int:
    if game_key == OTHER_GAME_KEY:
        return int(_other_game_role_id() or 0)
    return parse_game_key(game_key) or 0


def mention_content(game_key: str) -> str | None:
    """通知用のロールメンション（ゲーム／その他ロール）。"""
    role_id = role_id_for_game_key(game_key)
    if not role_id:
        return None
    return f"<@&{role_id}>"


def kind_label_with_mention(game_key: str, label: str) -> str:
    """埋め込み「種類」用。ラベル＋ロールメンション。"""
    mention = mention_content(game_key)
    text = (label or "").strip() or "—"
    if not mention:
        return text
    return f"{text}\n{mention}"


def _text_channel(guild: discord.Guild, channel_id: int) -> discord.TextChannel | None:
    if not channel_id:
        return None
    channel = guild.get_channel(channel_id)
    return channel if isinstance(channel, discord.TextChannel) else None
