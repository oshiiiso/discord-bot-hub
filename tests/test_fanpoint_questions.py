"""おしーそへ送るの課金・CD・却下返金。"""

from __future__ import annotations

from pathlib import Path

from fanpoint import config as cfg
from fanpoint import points
from fanpoint import questions
from fanpoint.storage import FanpointStore


def test_question_always_paid_and_reject_refund(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    monkeypatch.setattr(cfg, "FANPOINT_QUESTION_COST", 30)
    monkeypatch.setattr(cfg, "FANPOINT_QUESTION_COOLDOWN_SECONDS", 0)
    store = FanpointStore(tmp_path / "fp.json")
    points.add_points(store, 1, 50, reason="t")

    prep = questions.prepare_submit(
        store, 1, anonymous=True, text_raw="こんにちは", excluded=False
    )
    assert prep.status == "ok" and prep.cost == 30 and prep.anonymous
    committed = questions.commit_submit(
        store,
        1,
        anonymous=True,
        display_name=prep.display_name,
        text=prep.text,
        cost=30,
    )
    assert committed.question_id
    _, wallet = points.balance(store, 1)
    assert wallet == 20
    questions.attach_staff_message(store, committed.question_id, 9001)
    row = questions.get_question(store, committed.question_id or "")
    assert row is not None
    assert questions.public_display(row) == questions.ANON_LABEL

    points.add_points(store, 1, 30, reason="t2")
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
    _, wallet2 = points.balance(store, 1)
    assert wallet2 == 20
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
    _, wallet3 = points.balance(store, 1)
    assert wallet3 == 50
    _m, earned, _w = points.balances(store, 1)
    assert earned == 80


def test_cooldown_blocks(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    monkeypatch.setattr(cfg, "FANPOINT_QUESTION_COST", 0)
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


def test_uses_oshi_dm_and_can_answer_user(monkeypatch) -> None:
    assert questions.uses_oshi_dm(cfg.QUESTION_KIND_LETTER)
    assert questions.uses_oshi_dm(cfg.QUESTION_KIND_COLLAB)
    assert not questions.uses_oshi_dm(cfg.QUESTION_KIND_QUESTION)
    assert not questions.uses_oshi_dm(cfg.QUESTION_KIND_STREAM)
    assert not questions.uses_oshi_dm(cfg.QUESTION_KIND_INQUIRY)

    monkeypatch.setattr(cfg, "FANPOINT_QUESTION_DM_USER_ID", 4242)
    monkeypatch.setattr(cfg, "HUB_ADMIN_ROLE_IDS", frozenset())
    monkeypatch.setattr(cfg, "FANPOINT_ADMIN_ROLE_IDS", frozenset())
    monkeypatch.setattr(cfg, "FANPOINT_QUESTION_ANSWER_ROLE_IDS", frozenset())

    class _U:
        def __init__(self, uid: int) -> None:
            self.id = uid
            self.roles = []
            self.guild_permissions = None

    assert questions.can_answer_user(_U(4242))
    assert not questions.can_answer_user(_U(1))


def test_letter_attach_marks_delivered(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    monkeypatch.setattr(cfg, "FANPOINT_QUESTION_COOLDOWN_SECONDS", 0)
    monkeypatch.setattr(cfg, "FANPOINT_LETTER_DAY_MAX", 3)
    store = FanpointStore(tmp_path / "fp.json")
    prep = questions.prepare_submit(
        store,
        3,
        anonymous=False,
        text_raw="応援してます",
        excluded=False,
        display_name="てすと",
        kind=cfg.QUESTION_KIND_LETTER,
    )
    assert prep.status == "ok" and prep.cost == 0
    committed = questions.commit_submit(
        store,
        3,
        anonymous=False,
        display_name=prep.display_name,
        text=prep.text,
        cost=0,
        kind=cfg.QUESTION_KIND_LETTER,
    )
    assert committed.question_id
    questions.attach_staff_message(
        store,
        committed.question_id,
        555,
        final_status=questions.STATUS_DELIVERED,
    )
    row = questions.get_question(store, committed.question_id)
    assert row is not None
    assert row.get("status") == questions.STATUS_DELIVERED
    assert int(row.get("staff_message_id") or 0) == 555
    user = store.user(3)
    assert int(user.get("daily", {}).get("letter_sends") or 0) == 1


def test_letter_refund_before_attach_skips_day_cap(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    monkeypatch.setattr(cfg, "FANPOINT_QUESTION_COOLDOWN_SECONDS", 0)
    store = FanpointStore(tmp_path / "fp.json")
    prep = questions.prepare_submit(
        store,
        4,
        anonymous=False,
        text_raw="DM失敗想定",
        excluded=False,
        display_name="てすと",
        kind=cfg.QUESTION_KIND_LETTER,
    )
    committed = questions.commit_submit(
        store,
        4,
        anonymous=False,
        display_name=prep.display_name,
        text=prep.text,
        cost=0,
        kind=cfg.QUESTION_KIND_LETTER,
    )
    assert committed.question_id
    questions.refund_submit(store, committed.question_id)
    assert questions.get_question(store, committed.question_id) is None
    assert int(store.user(4).get("daily", {}).get("letter_sends") or 0) == 0


def test_inquiry_free_day_cap(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    monkeypatch.setattr(cfg, "FANPOINT_QUESTION_COOLDOWN_SECONDS", 0)
    monkeypatch.setattr(cfg, "FANPOINT_INQUIRY_DAY_MAX", 5)
    store = FanpointStore(tmp_path / "fp.json")
    for i in range(5):
        prep = questions.prepare_submit(
            store,
            5,
            anonymous=True,
            text_raw=f"問い合わせ{i}",
            excluded=False,
            display_name="てすと",
            kind=cfg.QUESTION_KIND_INQUIRY,
        )
        assert prep.status == "ok" and prep.cost == 0 and not prep.anonymous
        committed = questions.commit_submit(
            store,
            5,
            anonymous=False,
            display_name=prep.display_name,
            text=prep.text,
            cost=0,
            kind=cfg.QUESTION_KIND_INQUIRY,
        )
        assert committed.question_id
        questions.attach_staff_message(store, committed.question_id, 7000 + i)
    assert int(store.user(5).get("daily", {}).get("inquiry_sends") or 0) == 5
    blocked = questions.prepare_submit(
        store,
        5,
        anonymous=False,
        text_raw="6通目",
        excluded=False,
        display_name="てすと",
        kind=cfg.QUESTION_KIND_INQUIRY,
    )
    assert blocked.status == "day_cap"
    assert questions.kind_label(cfg.QUESTION_KIND_INQUIRY) == "お問い合わせ"
    assert questions.kind_emoji(cfg.QUESTION_KIND_INQUIRY) == "📨"


def test_fence_and_quote() -> None:
    from fanpoint.textfmt import fence, quote

    assert fence("hello") == "```hello```"
    assert "'''" in fence("a```b")
    assert fence("a\nb") == "```\na\nb\n```"
    assert quote("hello") == "> hello"
    assert quote("a\nb") == "> a\n> b"
    block = questions.letter_question_block("匿名", "test", kind=cfg.QUESTION_KIND_QUESTION)
    assert "📮" in block and "質問" in block and "匿名" in block
    stream_block = questions.letter_question_block(
        "てすと", "配信して", kind=cfg.QUESTION_KIND_STREAM
    )
    assert "🎮" in stream_block and "配信リクエスト" in stream_block
    assert questions.answer_block("OK") == "■回答\nOK"
    assert questions.reason_block("内容が不適切") == "■却下理由\n内容が不適切"
    assert not questions.letter_question_block(
        "匿名", "test", kind=cfg.QUESTION_KIND_QUESTION
    ).startswith(">")
    assert questions.kind_emoji(cfg.QUESTION_KIND_LETTER) == "💌"
    assert questions.kind_emoji(cfg.QUESTION_KIND_COLLAB) == "🤝"
