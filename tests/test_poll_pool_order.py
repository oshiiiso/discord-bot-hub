"""アンケートプールのランダム出題・次予約・一覧。"""

from __future__ import annotations

from pathlib import Path

from fanpoint.polls import (
    POLL_LIST_PAGE_SIZE,
    format_pool_page,
    get_forced_next,
    parse_poll_file,
    pool_count,
    pop_for_post,
    set_forced_next,
)
from fanpoint.storage import FanpointStore


def _fill(store: FanpointStore, *questions: str) -> None:
    store.data["poll_pool"] = [
        {"question": q, "option_a": "a", "option_b": "b"} for q in questions
    ]
    store.data["poll_next"] = None
    store.save()


def test_pop_for_post_uses_forced_next(tmp_path: Path) -> None:
    store = FanpointStore(tmp_path / "fp.json")
    _fill(store, "一問目", "二問目", "三問目")
    assert set_forced_next(store, 3)["question"] == "三問目"
    assert get_forced_next(store)["question"] == "三問目"
    assert pool_count(store) == 3
    assert [p["question"] for p in store.data["poll_pool"]] == ["一問目", "二問目"]
    assert pop_for_post(store)["question"] == "三問目"
    assert get_forced_next(store) is None
    assert pool_count(store) == 2


def test_set_forced_next_replaces_previous(tmp_path: Path) -> None:
    store = FanpointStore(tmp_path / "fp.json")
    _fill(store, "一問目", "二問目", "三問目")
    set_forced_next(store, 1)
    set_forced_next(store, 1)  # 当時の No.1＝二問目
    assert get_forced_next(store)["question"] == "二問目"
    qs = {p["question"] for p in store.data["poll_pool"]}
    assert qs == {"一問目", "三問目"}
    assert set_forced_next(store, 99) is None


def test_pop_for_post_random_without_forced(tmp_path: Path) -> None:
    store = FanpointStore(tmp_path / "fp.json")
    _fill(store, "一問目")
    assert pop_for_post(store)["question"] == "一問目"
    assert pop_for_post(store) is None


def test_restore_forced_next_on_failed_post_path(tmp_path: Path) -> None:
    """投稿失敗時の戻し先: 予約経由は poll_next、それ以外はプール。"""
    store = FanpointStore(tmp_path / "fp.json")
    _fill(store, "一問目", "二問目")
    set_forced_next(store, 2)
    from_forced = get_forced_next(store) is not None
    item = pop_for_post(store)
    assert from_forced and item["question"] == "二問目"
    assert get_forced_next(store) is None
    store.data["poll_next"] = {
        "question": item["question"],
        "option_a": item["option_a"],
        "option_b": item["option_b"],
    }
    store.save()
    assert get_forced_next(store)["question"] == "二問目"
    assert [p["question"] for p in store.data["poll_pool"]] == ["一問目"]


def test_format_pool_page_numbers(tmp_path: Path) -> None:
    store = FanpointStore(tmp_path / "fp.json")
    qs = [f"Q{i}" for i in range(1, POLL_LIST_PAGE_SIZE + 3)]
    _fill(store, *qs)
    preview, count, page, pages = format_pool_page(store, page=1)
    assert count == POLL_LIST_PAGE_SIZE + 2
    assert page == 1
    assert pages == 2
    assert preview.startswith("1. Q1")
    assert f"{POLL_LIST_PAGE_SIZE}. Q{POLL_LIST_PAGE_SIZE}" in preview
    preview2, _, page2, _ = format_pool_page(store, page=2)
    assert page2 == 2
    assert preview2.startswith(f"{POLL_LIST_PAGE_SIZE + 1}. Q{POLL_LIST_PAGE_SIZE + 1}")


def test_batch_file_under_import_limit() -> None:
    path = Path(__file__).resolve().parents[1] / "data" / "fanpoint_poll_batch.txt"
    items = parse_poll_file(path.name, path.read_bytes())
    assert len(items) >= 800
