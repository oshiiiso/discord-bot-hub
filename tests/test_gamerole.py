"""やってるゲームのパース単体テスト。"""

from __future__ import annotations

from gamerole.config import parse_items


def test_parse_gamerole_items(monkeypatch) -> None:
    items = parse_items("⚔️:111:原神:222:333,🚂:444:スタレ:555,bad,::")
    assert len(items) == 2
    assert items[0].emoji == "⚔️"
    assert items[0].role_id == 111
    assert items[0].label == "原神"
    assert items[0].visibility_ids == (222, 333)
    assert items[1].role_id == 444 and items[1].label == "スタレ"
    assert parse_items("") == ()
    monkeypatch.delenv("GAMEROLE_ITEMS", raising=False)
    assert parse_items(None) == ()


def test_parse_gamerole_custom_emoji() -> None:
    items = parse_items("<:genshin:999001>:111:原神:222,<a:starrail:999002>:444:スタレ")
    assert len(items) == 2
    assert items[0].emoji == "<:genshin:999001>"
    assert items[0].role_id == 111
    assert items[0].visibility_ids == (222,)
    assert items[1].emoji == "<a:starrail:999002>"
    assert items[1].role_id == 444
    assert items[1].visibility_ids == ()
