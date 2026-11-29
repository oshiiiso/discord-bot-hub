"""上位ロールゲート。"""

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
        ),
    )


def test_senior_requires_role_even_with_manage_guild(monkeypatch) -> None:
    from cogs import fanpoint as cog_mod

    monkeypatch.setattr(hub_perm, "HUB_ADMIN_ROLE_IDS", frozenset({10}))
    monkeypatch.setattr(hub_perm, "HUB_SENIOR_ROLE_IDS", frozenset({20}))

    mg = _member(manage_guild=True, role_ids=[])
    assert cog_mod._is_admin(mg) is True
    assert cog_mod._is_senior(mg) is False

    both = _member(manage_guild=True, role_ids=[20])
    assert cog_mod._is_senior(both) is True

    admin_only = _member(manage_guild=False, role_ids=[10])
    assert cog_mod._is_admin(admin_only) is True
    assert cog_mod._is_senior(admin_only) is False

    senior = _member(manage_guild=False, role_ids=[10, 20])
    assert cog_mod._is_senior(senior) is True


def test_senior_empty_env_rejects_all(monkeypatch) -> None:
    from cogs import fanpoint as cog_mod

    monkeypatch.setattr(hub_perm, "HUB_ADMIN_ROLE_IDS", frozenset({10}))
    monkeypatch.setattr(hub_perm, "HUB_SENIOR_ROLE_IDS", frozenset())

    m = _member(manage_guild=True, role_ids=[10])
    assert cog_mod._is_admin(m) is True
    assert cog_mod._is_senior(m) is False
