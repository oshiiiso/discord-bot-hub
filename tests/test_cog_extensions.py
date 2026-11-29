"""機能スイッチと COG_EXTENSIONS。"""

from __future__ import annotations

from config import build_cog_extensions


def test_build_cog_extensions_filters_by_flags() -> None:
    assert build_cog_extensions(
        fancode=True,
        buildcard=False,
        recruit=True,
        fanpoint=False,
        gamerole=True,
    ) == (
        "cogs.hub",
        "cogs.fancode",
        "cogs.recruit",
        "cogs.gamerole",
    )


def test_build_cog_extensions_all_off() -> None:
    assert build_cog_extensions(
        fancode=False,
        buildcard=False,
        recruit=False,
        fanpoint=False,
        gamerole=False,
    ) == ("cogs.hub",)
