"""表示名の末尾インクリメント。"""

from __future__ import annotations

from fanpoint.shop_catalog import allocate_unique_label


def test_allocate_unique_label_basic() -> None:
    assert allocate_unique_label([], "ほし") == "ほし"
    assert allocate_unique_label(["ほし"], "ほし") == "ほし-2"
    assert allocate_unique_label(["ほし", "ほし-2"], "ほし") == "ほし-3"


def test_allocate_unique_label_casefold() -> None:
    assert allocate_unique_label(["Cat"], "cat") == "cat-2"
