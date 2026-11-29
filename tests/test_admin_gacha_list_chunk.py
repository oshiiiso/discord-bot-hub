"""管理 list のページ分割（最大25件）。"""

from cogs.fanpoint import ADMIN_GACHA_LIST_PAGE_SIZE, _admin_list_chunk


def test_admin_list_chunk_empty() -> None:
    chunk, page, pages = _admin_list_chunk([], 3)
    assert chunk == [] and page == 0 and pages == 0


def test_admin_list_chunk_pages() -> None:
    pool = list(range(60))
    chunk, page, pages = _admin_list_chunk(pool, 0)
    assert pages == 3
    assert page == 0
    assert chunk == list(range(ADMIN_GACHA_LIST_PAGE_SIZE))
    chunk2, page2, _ = _admin_list_chunk(pool, 1)
    assert page2 == 1
    assert chunk2[0] == ADMIN_GACHA_LIST_PAGE_SIZE
    chunk3, page3, _ = _admin_list_chunk(pool, 99)
    assert page3 == 2
    assert chunk3 == list(range(50, 60))


def test_admin_list_chunk_size_constant() -> None:
    assert ADMIN_GACHA_LIST_PAGE_SIZE == 25
