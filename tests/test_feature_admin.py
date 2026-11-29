"""機能別 ADMIN ロール。"""

from __future__ import annotations

from types import SimpleNamespace

import hub_permissions as hub_perm


def _member(*, manage_guild: bool = False, role_ids: list[int] | None = None) -> SimpleNamespace:
    roles = [SimpleNamespace(id=i) for i in (role_ids or [])]
    return SimpleNamespace(
        roles=roles,
        guild_permissions=SimpleNamespace(
            manage_guild=manage_guild,
            administrator=False,
            manage_roles=False,
        ),
    )


def test_feature_admin_accepts_feature_role_without_hub(monkeypatch) -> None:
    monkeypatch.setattr(hub_perm, "HUB_ADMIN_ROLE_IDS", frozenset({10}))
    feature = frozenset({99})
    only_feature = _member(role_ids=[99])
    assert hub_perm.is_feature_admin(only_feature, feature) is True
    assert hub_perm.is_hub_admin(only_feature) is False
    assert hub_perm.is_hub_senior(only_feature) is False


def test_feature_admin_hub_covers_all(monkeypatch) -> None:
    monkeypatch.setattr(hub_perm, "HUB_ADMIN_ROLE_IDS", frozenset({10}))
    hub = _member(role_ids=[10])
    assert hub_perm.is_feature_admin(hub, frozenset({99})) is True
    assert hub_perm.is_feature_admin(hub, frozenset()) is True


def test_feature_admin_empty_feature_roles_needs_hub(monkeypatch) -> None:
    monkeypatch.setattr(hub_perm, "HUB_ADMIN_ROLE_IDS", frozenset({10}))
    other = _member(role_ids=[99])
    assert hub_perm.is_feature_admin(other, frozenset()) is False
