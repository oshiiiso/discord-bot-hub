"""交換コード追加通知用：gamerole と同じゲームロールを解決する。"""

from __future__ import annotations

from fancode.config import GAME_CONFIG

# FanCode キー → GAMEROLE_ITEMS の label 候補（表示名のゆれ吸収）
_LABEL_ALIASES: dict[str, frozenset[str]] = {
    "genshin": frozenset({"原神"}),
    "starrail": frozenset({"崩壊：スターレイル", "スタレ", "スターレイル", "崩スタ"}),
    "zzz": frozenset({"ゼンレスゾーンゼロ", "ゼンゼロ", "ZZZ", "zzz"}),
    "wuthering": frozenset({"鳴潮"}),
}


def _aliases_for(game_key: str) -> set[str]:
    aliases = set(_LABEL_ALIASES.get(game_key, ()))
    conf = GAME_CONFIG.get(game_key) or {}
    name = str(conf.get("name") or "").strip()
    if name:
        aliases.add(name)
    return aliases


def resolve_notify_role_id(
    game_key: str,
    channel_id: int,
    *,
    category_id: int | None = None,
) -> int | None:
    """gamerole のロール ID。

    優先: 可視対象にコードCHまたは親カテゴリが含まれるもの。
    次点: label 一致（原神／スタレ／ゼンゼロ／鳴潮などのゆれ吸収）。
    """
    try:
        from gamerole.config import GAMEROLE_ITEMS
    except Exception:
        return None
    items = GAMEROLE_ITEMS
    if not items:
        return None

    targets = {int(channel_id or 0), int(category_id or 0)}
    targets.discard(0)
    if targets:
        for item in items:
            vis = set(item.visibility_ids or ())
            if targets & vis:
                return int(item.role_id)

    aliases = {a.casefold() for a in _aliases_for(game_key) if a}
    if not aliases:
        return None
    for item in items:
        label = str(item.label or "").strip()
        if label and label.casefold() in aliases:
            return int(item.role_id)
    return None
