"""スコープ一括削除。"""

from __future__ import annotations

from pathlib import Path

from fanpoint import admin_purge
from fanpoint import config as cfg
from fanpoint import points
from fanpoint import questions
from fanpoint import shop_catalog
from fanpoint.storage import FanpointStore


def test_purge_questions_dry_and_execute(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    store = FanpointStore(tmp_path / "fp.json")
    committed = questions.commit_submit(
        store,
        1,
        anonymous=True,
        display_name="",
        text="hello",
        cost=0,
    )
    assert committed.question_id
    prev = admin_purge.preview(store, "questions")
    assert prev["questions"] == 1
    assert questions.get_question(store, committed.question_id)

    out = admin_purge.execute(store, "questions")
    assert out["removed"] == 1
    assert questions.get_question(store, committed.question_id) is None
    assert admin_purge.preview(store, "questions")["questions"] == 0


def test_purge_users_and_polls(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    store = FanpointStore(tmp_path / "fp.json")
    points.add_points(store, 7, 40, reason="t")
    store.data["poll_pool"] = [{"q": "a", "a": "1", "b": "2"}]
    store.data["active_poll"] = {"id": "x"}
    store.save()

    assert admin_purge.preview(store, "users")["users"] >= 1
    admin_purge.execute(store, "users")
    _m, earned, bal = points.balances(store, 7)
    assert earned == 0 and bal == 0

    admin_purge.execute(store, "polls")
    assert store.data.get("poll_pool") == []
    assert store.data.get("active_poll") in (None, {})


def test_purge_all_runs_parts(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    store = FanpointStore(tmp_path / "fp.json")
    points.add_points(store, 3, 10, reason="t")
    store.data["poll_pool"] = [{"q": "a", "a": "1", "b": "2"}]
    store.data["questions"] = {"q1": {"id": "q1"}}
    store.save()

    prev = admin_purge.preview(store, "all")
    assert prev["scope"] == "all"
    assert "users" in prev["parts"]
    assert prev["parts"]["users"]["users"] >= 1
    assert prev["parts"]["polls"]["pool"] == 1

    out = admin_purge.execute(store, "all")
    assert out["executed"] is True
    assert set(out["parts"]) >= {"users", "polls", "questions"}
    _m, earned, bal = points.balances(store, 3)
    assert earned == 0 and bal == 0
    assert store.data.get("poll_pool") == []
    assert store.data.get("questions") == {}


def test_purge_shop_colors_only(tmp_path: Path) -> None:
    cat = shop_catalog.reset_catalog_for_tests(tmp_path / "shop.json")
    cat.upsert(
        {
            "id": "color_test_purge",
            "kind": shop_catalog.KIND_COLOR,
            "label": "テスト色",
            "role_id": 1,
            "price": 10,
        }
    )
    cat.upsert(
        {
            "id": "seal_keep",
            "kind": shop_catalog.KIND_SEAL,
            "label": "残すシール",
            "price": 1,
            "file": "x.png",
        }
    )
    store = FanpointStore(tmp_path / "fp.json")
    prev = admin_purge.preview(store, "shop")
    assert prev["catalog_items"] == 1
    admin_purge.execute(store, "shop")
    cat2 = shop_catalog.get_catalog()
    assert cat2.get("color_test_purge") is None
    assert cat2.get("seal_keep") is not None
