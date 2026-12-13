"""作品募集の受付・採用／却下。"""

from __future__ import annotations

from pathlib import Path

from fanpoint import art_submissions as submits
from fanpoint import arts
from fanpoint import config as cfg
from fanpoint.storage import FanpointStore


def _png_bytes() -> bytes:
    # 最小に近い有効 PNG（1x1）
    import base64

    return base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    )


def test_single_requires_title_and_accept(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    monkeypatch.setattr(cfg, "FANPOINT_ART_SUBMIT_STAFF_CHANNEL_ID", 123)
    monkeypatch.setattr(cfg, "FANPOINT_ART_SUBMIT_DIR", tmp_path / "submits")
    monkeypatch.setattr(cfg, "FANPOINT_ART_DIR", tmp_path / "arts")
    monkeypatch.setattr(cfg, "FANPOINT_ART_SUBMIT_COOLDOWN_SECONDS", 0)
    store = FanpointStore(tmp_path / "fp.json")

    empty = submits.create_pending(
        store,
        7,
        excluded=False,
        title_raw="",
        filename="a.png",
        content_type="image/png",
        raw=_png_bytes(),
    )
    assert empty.status == "empty_title"

    prepared = submits.create_pending(
        store,
        7,
        excluded=False,
        title_raw="夕焼け",
        filename="a.png",
        content_type="image/png",
        raw=_png_bytes(),
    )
    assert prepared.status == "ok" and prepared.submission_id
    assert prepared.image_count == 1 and not prepared.from_zip
    submits.attach_staff_message(store, prepared.submission_id, 9001)

    accepted = submits.mark_accepted(store, prepared.submission_id, by=99)
    assert accepted.status == "ok" and len(accepted.art_ids) == 1
    entry = arts.get_entry(accepted.art_ids[0])
    assert entry is not None
    assert entry.author_id == 7
    assert entry.display_name == "夕焼け"
    assert entry.state == arts.STATE_WAITING

    row = submits.get_submission(store, prepared.submission_id)
    assert row is not None and row.get("status") == submits.STATUS_ACCEPTED
    assert not submits.submit_dir(prepared.submission_id).exists()


def test_reject_cleans_files(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    monkeypatch.setattr(cfg, "FANPOINT_ART_SUBMIT_STAFF_CHANNEL_ID", 123)
    monkeypatch.setattr(cfg, "FANPOINT_ART_SUBMIT_DIR", tmp_path / "submits")
    monkeypatch.setattr(cfg, "FANPOINT_ART_SUBMIT_COOLDOWN_SECONDS", 0)
    store = FanpointStore(tmp_path / "fp.json")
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
    assert submits.submit_dir(prepared.submission_id).is_dir()
    rejected = submits.mark_rejected(
        store, prepared.submission_id, by=1, reason="内容が不適切"
    )
    assert rejected is not None
    assert rejected.get("reject_reason") == "内容が不適切"
    assert not submits.submit_dir(prepared.submission_id).exists()
    assert submits.submission_subject_text(rejected) == "x"


def test_submission_subject_zip_lists_names() -> None:
    row = {
        "from_zip": True,
        "files": [
            {"name": "a.png"},
            {"name": "b.png"},
            {"name": "c.png"},
        ],
    }
    text = submits.submission_subject_text(row)
    assert "zip（3 枚）" in text
    assert "・a.png" in text and "・c.png" in text


def test_preview_clear_candidates_by_age(tmp_path: Path, monkeypatch) -> None:
    from datetime import timedelta

    from fanpoint.timeutil import now

    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    monkeypatch.setattr(cfg, "FANPOINT_ART_SUBMIT_DIR", tmp_path / "submits")
    monkeypatch.setattr(cfg, "FANPOINT_ART_SUBMIT_PREVIEW_KEEP_DAYS", 90)
    store = FanpointStore(tmp_path / "fp.json")
    bag = store.data.setdefault("art_submissions", {})
    old = (now() - timedelta(days=91)).isoformat()
    recent = (now() - timedelta(days=10)).isoformat()
    bag["000001"] = {
        "id": "000001",
        "status": submits.STATUS_ACCEPTED,
        "staff_message_id": 111,
        "staff_preview_cleared": False,
        "reviewed_at": old,
    }
    bag["000002"] = {
        "id": "000002",
        "status": submits.STATUS_REJECTED,
        "staff_message_id": 222,
        "staff_preview_cleared": False,
        "reviewed_at": recent,
    }
    bag["000003"] = {
        "id": "000003",
        "status": submits.STATUS_ACCEPTED,
        "staff_message_id": 333,
        "staff_preview_cleared": True,
        "reviewed_at": old,
    }
    store.save()
    found = submits.list_preview_clear_candidates(store, limit=10)
    assert [r["id"] for r in found] == ["000001"]
    submits.mark_staff_preview_cleared(store, "000001")
    assert submits.list_preview_clear_candidates(store, limit=10) == []


def test_list_and_format_submission_detail(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    monkeypatch.setattr(cfg, "FANPOINT_ART_SUBMIT_STAFF_CHANNEL_ID", 123)
    monkeypatch.setattr(cfg, "FANPOINT_ART_SUBMIT_DIR", tmp_path / "submits")
    monkeypatch.setattr(cfg, "FANPOINT_ART_SUBMIT_COOLDOWN_SECONDS", 0)
    store = FanpointStore(tmp_path / "fp.json")
    prepared = submits.create_pending(
        store,
        42,
        excluded=False,
        title_raw="匿名作",
        filename="c.png",
        content_type="image/png",
        raw=_png_bytes(),
        anonymous=True,
    )
    assert prepared.status == "ok" and prepared.submission_id
    submits.attach_staff_message(store, prepared.submission_id, 555)
    rows = submits.list_submissions(store, status="pending")
    assert len(rows) == 1
    assert rows[0]["id"] == prepared.submission_id
    detail = submits.format_submission_detail(
        rows[0],
        sender_name="送信者名",
        reviewer_name=None,
    )
    assert "作品募集" in detail
    assert "送信者名" in detail
    assert "`42`" in detail or "42" in detail
    assert "匿名" in detail
    assert submits.status_label("pending") == "審査待ち"
