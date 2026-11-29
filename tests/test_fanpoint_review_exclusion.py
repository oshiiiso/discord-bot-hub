"""絵募集・質問箱のスタッフ排他（二人同時シナリオを単体で再現）。"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from fanpoint import art_submissions as submits
from fanpoint import config as cfg
from fanpoint import questions
from fanpoint.storage import FanpointStore


def _png_bytes() -> bytes:
    import base64

    return base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    )


def _zip_two_pngs() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("one.png", _png_bytes())
        zf.writestr("two.png", _png_bytes())
    return buf.getvalue()


def _art_env(tmp_path: Path, monkeypatch) -> FanpointStore:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    monkeypatch.setattr(cfg, "FANPOINT_ART_SUBMIT_STAFF_CHANNEL_ID", 123)
    monkeypatch.setattr(cfg, "FANPOINT_ART_SUBMIT_DIR", tmp_path / "submits")
    monkeypatch.setattr(cfg, "FANPOINT_ART_DIR", tmp_path / "arts")
    monkeypatch.setattr(cfg, "FANPOINT_ART_SUBMIT_COOLDOWN_SECONDS", 0)
    return FanpointStore(tmp_path / "fp.json")


def test_art_claim_blocks_second_staffer(tmp_path: Path, monkeypatch) -> None:
    store = _art_env(tmp_path, monkeypatch)
    prepared = submits.create_pending(
        store,
        7,
        excluded=False,
        title_raw="夕焼け",
        filename="a.png",
        content_type="image/png",
        raw=_png_bytes(),
    )
    assert prepared.submission_id
    sid = prepared.submission_id

    assert submits.claim_for_review(store, sid, 101).status == "ok"
    busy = submits.claim_for_review(store, sid, 202)
    assert busy.status == "busy"
    assert busy.holder_id == 101

    # 担当外は採用できない
    other = submits.mark_accepted(store, sid, by=202)
    assert other.status == "busy"
    assert other.holder_id == 101

    # 担当者なら採用できる
    ok = submits.mark_accepted(store, sid, by=101)
    assert ok.status == "ok"
    row = submits.get_submission(store, sid)
    assert row is not None and row.get("status") == submits.STATUS_ACCEPTED
    assert row.get("review_claimed_by") in (None, 0)


def test_art_reject_blocked_while_other_holds(tmp_path: Path, monkeypatch) -> None:
    store = _art_env(tmp_path, monkeypatch)
    prepared = submits.create_pending(
        store,
        3,
        excluded=False,
        title_raw="x",
        filename="b.png",
        content_type="image/png",
        raw=_png_bytes(),
    )
    assert prepared.submission_id
    sid = prepared.submission_id
    assert submits.claim_for_review(store, sid, 11).status == "ok"
    assert submits.mark_rejected(store, sid, by=22, reason="重複") is None
    rejected = submits.mark_rejected(store, sid, by=11, reason="重複")
    assert rejected is not None
    assert rejected.get("status") == submits.STATUS_REJECTED


def test_zip_decisions_only_claimer(tmp_path: Path, monkeypatch) -> None:
    store = _art_env(tmp_path, monkeypatch)
    prepared = submits.create_pending(
        store,
        7,
        excluded=False,
        title_raw="",
        filename="pack.zip",
        content_type="application/zip",
        raw=_zip_two_pngs(),
    )
    assert prepared.status == "ok" and prepared.from_zip and prepared.submission_id
    sid = prepared.submission_id
    assert prepared.image_count == 2

    assert submits.claim_for_review(store, sid, 101).status == "ok"
    # 別人はページ移動・判定できない
    assert submits.set_zip_review_index(store, sid, 1, by=202) is None
    assert (
        submits.set_zip_file_decision(store, sid, by=202, decision="accepted") is None
    )

    # 担当が全枚判定
    assert (
        submits.set_zip_file_decision(store, sid, by=101, decision="accepted")
        is not None
    )
    row = submits.get_submission(store, sid)
    assert row is not None
    assert submits.zip_review_index(row) == 1
    assert (
        submits.set_zip_file_decision(store, sid, by=101, decision="rejected")
        is not None
    )
    row = submits.get_submission(store, sid)
    assert row is not None and submits.zip_all_decided(row)

    # 別人は確定できない
    busy = submits.mark_zip_finalized(store, sid, by=202, reject_reason="画質")
    assert busy.status == "busy"

    done = submits.mark_zip_finalized(store, sid, by=101, reject_reason="画質")
    assert done.status == "ok"
    assert len(done.art_ids) == 1
    final = submits.get_submission(store, sid)
    assert final is not None
    assert final.get("status") == submits.STATUS_ACCEPTED
    assert final.get("review_claimed_by") in (None, 0)


def test_question_claim_blocks_second_before_answer(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    monkeypatch.setattr(cfg, "FANPOINT_QUESTION_COOLDOWN_SECONDS", 0)
    store = FanpointStore(tmp_path / "fp.json")
    committed = questions.commit_submit(
        store,
        55,
        anonymous=True,
        display_name="匿名",
        text="こんにちは",
        cost=0,
    )
    assert committed.status == "ok" and committed.question_id
    qid = committed.question_id

    assert questions.claim_for_review(store, qid, 101).status == "ok"
    busy = questions.claim_for_review(store, qid, 202)
    assert busy.status == "busy" and busy.holder_id == 101

    # 担当外は回答・却下できない（公開前に弾く想定）
    assert (
        questions.mark_answered(
            store,
            qid,
            answer_text="はい",
            answer_by=202,
            public_message_id=1,
        )
        is None
    )
    assert questions.mark_rejected(store, qid, by=202, reason="不適切") is None

    answered = questions.mark_answered(
        store,
        qid,
        answer_text="はい",
        answer_by=101,
        public_message_id=999,
    )
    assert answered is not None
    assert answered.get("status") == questions.STATUS_ANSWERED
    assert answered.get("review_claimed_by") in (None, 0)
