"""explain / seed-rank / grant-balance / question list など。"""

from __future__ import annotations

from pathlib import Path

from fanpoint import admin_debug
from fanpoint import admin_explain
from fanpoint import admin_seed
from fanpoint import config as cfg
from fanpoint import points
from fanpoint import questions
from fanpoint import ranking
from fanpoint.storage import FanpointStore


def test_seed_rank_and_clear(tmp_path: Path) -> None:
    store = FanpointStore(tmp_path / "fp.json")
    points.add_points(store, 10, 40, reason="t")
    summary = admin_seed.seed_rank(
        store,
        member_ids=[10, 11],
        count=5,
        monthly_max=50,
        total_max=100,
        clear_first=True,
    )
    assert summary["count"] == 5
    assert summary["real"] == 2
    assert summary["virtual"] == 3
    assert len(admin_seed.seed_user_ids(store)) == 5
    _, total10, _ = points.balances(store, 10)
    assert total10 > 0
    label = admin_seed.seed_label(store, admin_seed.SEED_UID_BASE + 1)
    assert label and label.startswith("テストユーザー")
    allowed = admin_seed.expand_allowed_ids(store, {10, 11})
    assert allowed is not None
    assert admin_seed.SEED_UID_BASE + 1 in allowed
    top = ranking.leaderboard(store, mode="total", allowed_user_ids=allowed, limit=10)
    assert len(top) >= 1
    cleared = admin_seed.clear_seed(store)
    assert cleared["cleared"] == 5
    assert not admin_seed.seed_user_ids(store)
    _, total_after, wallet = points.balances(store, 10)
    assert total_after == 40
    assert wallet == 40


def test_grant_balance_add_and_floor(tmp_path: Path) -> None:
    store = FanpointStore(tmp_path / "fp.json")
    points.add_points(store, 1, 20, reason="t")
    add = admin_debug.grant_balance(store, 1, 15, mode="add")
    assert add["after"] == 35
    floor = admin_debug.grant_balance(store, 1, 50, mode="floor")
    assert floor["after"] == 50
    floor2 = admin_debug.grant_balance(store, 1, 10, mode="floor")
    assert floor2["after"] == 50


def test_clear_question_free(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    monkeypatch.setattr(cfg, "FANPOINT_QUESTION_COOLDOWN_SECONDS", 0)
    store = FanpointStore(tmp_path / "fp.json")
    prep = questions.prepare_submit(
        store, 7, anonymous=True, text_raw="hello", excluded=False
    )
    committed = questions.commit_submit(
        store,
        7,
        anonymous=True,
        display_name=prep.display_name,
        text=prep.text,
        cost=0,
    )
    questions.attach_staff_message(store, committed.question_id or "", 1)
    assert store.user(7).get("question_used_free") is True
    admin_debug.clear_question_free(store, 7)
    assert store.user(7).get("question_used_free") is False
    prep2 = questions.prepare_submit(
        store, 7, anonymous=True, text_raw="again", excluded=False
    )
    assert prep2.status == "ok" and prep2.cost == 0


def test_question_list_and_show_helpers(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    monkeypatch.setattr(cfg, "FANPOINT_QUESTION_COOLDOWN_SECONDS", 0)
    store = FanpointStore(tmp_path / "fp.json")
    for text in ("a", "b"):
        prep = questions.prepare_submit(
            store, 3, anonymous=True, text_raw=text, excluded=False
        )
        committed = questions.commit_submit(
            store,
            3,
            anonymous=True,
            display_name=prep.display_name,
            text=prep.text,
            cost=0,
        )
        questions.attach_staff_message(store, committed.question_id or "", hash(text))
    pending = questions.list_questions(store, status="pending")
    assert len(pending) == 2
    line = questions.format_question_line(pending[0])
    assert "`" in line
    detail = questions.format_question_detail(pending[0])
    assert "質問" in detail


def test_explain_user_and_message(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_CHAT_DAY_MAX", 30)
    store = FanpointStore(tmp_path / "fp.json")
    points.add_points(store, 2, 10, reason="t")
    text = admin_explain.explain_user(store, 2)
    assert "残Pt" in text or "wallet" in text or "**10**" in text or "10" in text
    daily = points.ensure_daily(store.user(2))
    ok = admin_explain.explain_message_scoring(
        kind="chat",
        author_bot=False,
        excluded=False,
        empty_or_sticker_only=False,
        is_thread=False,
        daily=daily,
    )
    assert "加点見込み" in ok
    empty = admin_explain.explain_message_scoring(
        kind="chat",
        author_bot=False,
        excluded=False,
        empty_or_sticker_only=True,
        is_thread=False,
        daily=daily,
    )
    assert "加点なし" in empty


def test_format_daily_show_includes_question(tmp_path: Path) -> None:
    store = FanpointStore(tmp_path / "fp.json")
    text = points.format_daily_show(store, 99)
    assert "質問箱" in text
