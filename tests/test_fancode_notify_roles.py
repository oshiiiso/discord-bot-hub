"""FanCode 追加通知のロール解決。"""

from __future__ import annotations

from types import SimpleNamespace

from fancode.notify_roles import resolve_notify_role_id


def test_resolve_by_visibility_channel(monkeypatch) -> None:
    items = (
        SimpleNamespace(
            emoji="⚔️",
            role_id=111,
            label="原神",
            visibility_ids=(222, 333),
        ),
        SimpleNamespace(
            emoji="🚂",
            role_id=444,
            label="スタレ",
            visibility_ids=(555,),
        ),
    )
    monkeypatch.setattr("gamerole.config.GAMEROLE_ITEMS", items)
    assert resolve_notify_role_id("genshin", 333) == 111
    assert resolve_notify_role_id("starrail", 555) == 444


def test_resolve_by_visibility_category(monkeypatch) -> None:
    """本番どおり可視対象がカテゴリIDだけのときも親カテゴリで当たる。"""
    items = (
        SimpleNamespace(
            emoji="⚔️",
            role_id=111,
            label="原神",
            visibility_ids=(999001,),
        ),
    )
    monkeypatch.setattr("gamerole.config.GAMEROLE_ITEMS", items)
    assert resolve_notify_role_id("genshin", 12345, category_id=999001) == 111


def test_resolve_by_label_alias(monkeypatch) -> None:
    items = (
        SimpleNamespace(
            emoji="🚂",
            role_id=444,
            label="スタレ",
            visibility_ids=(),
        ),
    )
    monkeypatch.setattr("gamerole.config.GAMEROLE_ITEMS", items)
    assert resolve_notify_role_id("starrail", 0) == 444


def test_resolve_none_when_empty(monkeypatch) -> None:
    monkeypatch.setattr("gamerole.config.GAMEROLE_ITEMS", ())
    assert resolve_notify_role_id("genshin", 1) is None
