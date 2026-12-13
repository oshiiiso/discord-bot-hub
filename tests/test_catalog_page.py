"""ショップ／シール Select 用ページ分割。"""

from __future__ import annotations

from fanpoint.card_views import _catalog_page as card_page
from fanpoint.views import _catalog_page as view_page


def test_catalog_page_empty() -> None:
    chunk, page, pages = view_page([], 3)
    assert chunk == [] and page == 0 and pages == 1


def test_catalog_page_clamps_and_slices() -> None:
    items = list(range(30))
    chunk, page, pages = view_page(items, 0)
    assert chunk == list(range(25))
    assert page == 0 and pages == 2
    chunk2, page2, pages2 = view_page(items, 99)
    assert chunk2 == list(range(25, 30))
    assert page2 == 1 and pages2 == 2
    # card_views と同じ挙動
    assert card_page(items, 1) == view_page(items, 1)
