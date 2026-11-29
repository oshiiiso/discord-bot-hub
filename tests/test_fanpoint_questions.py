"""質問箱の課金・CD・却下返金。"""

from __future__ import annotations

from pathlib import Path

from fanpoint import config as cfg
from fanpoint import points
from fanpoint import questions
from fanpoint.storage import FanpointStore


def test_first_free_then_paid_and_reject_refund(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    monkeypatch.setattr(cfg, "FANPOINT_QUESTION_COST", 30)
    monkeypatch.setattr(cfg, "FANPOINT_QUESTION_COOLDOWN_SECONDS", 0)
    store = FanpointStore(tmp_path / "fp.json")

    prep = questions.prepare_submit(
        store, 1, anonymous=True, text_raw="こんにちは", excluded=False
    )
    assert prep.status == "ok" and prep.cost == 0 and prep.anonymous
    committed = questions.commit_submit(
        store,
        1,
        anonymous=True,
        display_name=prep.display_name,
        text=prep.text,
        cost=0,
    )
    assert committed.question_id
    questions.attach_staff_message(store, committed.question_id, 9001)
    user = store.user(1)
    assert user.get("question_used_free") is True
    row = questions.get_question(store, committed.question_id or "")
    assert row is not None
    assert questions.public_display(row) == questions.ANON_LABEL

    points.add_points(store, 1, 50, reason="t")
    prep2 = questions.prepare_submit(
        store,
        1,
        anonymous=False,
        text_raw="2回目",
        excluded=False,
        display_name="てすと",
    )
    assert prep2.status == "ok" and prep2.cost == 30 and not prep2.anonymous
    committed2 = questions.commit_submit(
        store,
        1,
        anonymous=False,
        display_name=prep2.display_name,
        text=prep2.text,
        cost=30,
    )
    assert committed2.question_id
    _, wallet = points.balance(store, 1)
    assert wallet == 20
    questions.attach_staff_message(store, committed2.question_id, 9002)
    row2 = questions.get_question(store, committed2.question_id or "")
    assert row2 is not None
    assert questions.public_display(row2) == "<@1>"
    assert questions.public_from_label(row2) == "<@1>"

    rejected = questions.mark_rejected(
        store, committed2.question_id, by=99, reason="内容が不適切"
    )
    assert rejected is not None
    assert rejected.get("reject_reason") == "内容が不適切"
    _, wallet2 = points.balance(store, 1)
    assert wallet2 == 50
    _m, earned, _w = points.balances(store, 1)
    assert earned == 50


def test_cooldown_blocks(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    monkeypatch.setattr(cfg, "FANPOINT_QUESTION_COOLDOWN_SECONDS", 3600)
    store = FanpointStore(tmp_path / "fp.json")
    prep = questions.prepare_submit(
        store, 2, anonymous=True, text_raw="x", excluded=False
    )
    committed = questions.commit_submit(
        store,
        2,
        anonymous=True,
        display_name=prep.display_name,
        text=prep.text,
        cost=0,
    )
    questions.attach_staff_message(store, committed.question_id or "", 1)
    blocked = questions.prepare_submit(
        store, 2, anonymous=True, text_raw="y", excluded=False
    )
    assert blocked.status == "cooldown" and blocked.cooldown_left > 0
    assert "秒" in questions.format_cooldown_left(45) or "45" in questions.format_cooldown_left(45)


def test_fence_and_quote() -> None:
    from fanpoint.textfmt import fence, quote, quote_titled

    assert fence("hello") == "```hello```"
    assert "'''" in fence("a```b")
    assert fence("a\nb") == "```\na\nb\n```"
    assert quote("hello") == "> hello"
    assert quote("a\nb") == "> a\n> b"
    block = quote_titled("📩 質問 (from 匿名)", "test")
    assert block == "> **📩 質問 (from 匿名)**\n> test"
    assert questions.answer_block("OK") == "■回答\n> OK"
    assert questions.reason_block("内容が不適切") == "■却下理由\n> 内容が不適切"
