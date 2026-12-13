"""みんなの作品：メンバー募集の受付・採用／却下。"""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fanpoint import arts
from fanpoint import config as cfg
from fanpoint import messages as msg
from fanpoint.gacha_filename import resolve_title_for_add
from fanpoint.questions import can_answer_member, member_label
from fanpoint.review_claim import ClaimResult, assert_claimer, clear_claim, try_claim
from fanpoint.storage import FanpointStore
from fanpoint.timeutil import format_iso_ymd_hm, now
from fanpoint.uploads import extract_images_from_attachment, is_zip
from logging_config import get_logger

logger = get_logger(__name__)

STATUS_PENDING = "pending"
STATUS_ACCEPTED = "accepted"
STATUS_REJECTED = "rejected"

REJECT_REASON_CHOICES: tuple[tuple[str, str], ...] = (
    ("inappropriate", "内容が不適切"),
    ("quality", "画質・サイズが足りない"),
    ("duplicate", "重複・すでに扱った内容"),
    ("rights", "権利・出典が不明／問題あり"),
    ("other", "その他（自分で書く）"),
)
REJECT_REASON_OTHER = "other"

can_review_member = can_answer_member


@dataclass
class PrepareResult:
    status: str  # ok / excluded / cooldown / empty_file / empty_title / disabled / no_images
    submission_id: str | None = None
    cooldown_left: int = 0
    from_zip: bool = False
    image_count: int = 0
    title: str = ""
    anonymous: bool = False


@dataclass
class AcceptResult:
    status: str  # ok / gone / fail / busy
    art_ids: list[str] = field(default_factory=list)
    skipped: int = 0
    holder_id: int = 0
    points_granted: int = 0


def _bag(store: FanpointStore) -> dict[str, Any]:
    raw = store.data.setdefault("art_submissions", {})
    if not isinstance(raw, dict):
        store.data["art_submissions"] = {}
        return store.data["art_submissions"]
    return raw


def _alloc_id(store: FanpointStore) -> str:
    bag = _bag(store)
    n = 1
    while f"{n:06d}" in bag:
        n += 1
    return f"{n:06d}"


def get_submission(store: FanpointStore, submission_id: str) -> dict[str, Any] | None:
    row = _bag(store).get(str(submission_id).strip())
    return row if isinstance(row, dict) else None


def status_label(status: str) -> str:
    key = str(status or "").strip()
    return {
        STATUS_PENDING: "審査待ち",
        STATUS_ACCEPTED: "採用済み",
        STATUS_REJECTED: "却下済み",
    }.get(key, key or "不明")


def list_submissions(
    store: FanpointStore,
    *,
    status: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """新しい順の募集一覧（管理 autocomplete／照会用）。"""
    rows = [r for r in _bag(store).values() if isinstance(r, dict)]
    if status:
        want = str(status).strip()
        rows = [r for r in rows if str(r.get("status") or "") == want]
    rows.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return rows[: max(0, int(limit))]


def format_submission_detail(
    row: dict[str, Any],
    *,
    sender_name: str | None = None,
    reviewer_name: str | None = None,
) -> str:
    """運営向け詳細（匿名でも送信者IDを出す）。"""
    sid = str(row.get("id") or "?")
    uid = int(row.get("user_id") or 0)
    anon = bool(row.get("anonymous"))
    from_zip = bool(row.get("from_zip"))
    files = row.get("files") if isinstance(row.get("files"), list) else []
    file_names = [
        str(f.get("name") or "").strip()
        for f in files
        if isinstance(f, dict) and str(f.get("name") or "").strip()
    ]
    title = str(row.get("title") or "").strip()
    if from_zip:
        title_line = "各ファイル名"
        files_line = "、".join(f"`{n}`" for n in file_names) or "—"
    else:
        title_line = title or "—"
        files_line = "、".join(f"`{n}`" for n in file_names) or "—"
    reviewed_by = row.get("reviewed_by")
    reviewer_uid = int(reviewed_by) if reviewed_by not in (None, "") else 0
    reviewer_line = (
        member_label(reviewer_name, reviewer_uid) if reviewer_uid else "—"
    )
    reason = str(row.get("reject_reason") or "").strip()
    reason_part = f"却下理由： {reason}\n" if reason else ""
    accepted = row.get("accepted_art_ids") if isinstance(row.get("accepted_art_ids"), list) else []
    arts_line = "、".join(f"`{a}`" for a in accepted) if accepted else "—"
    staff_mid = int(row.get("staff_message_id") or 0)
    return msg.ADM_ART_SUBMIT_SHOW.format(
        id=sid,
        status=status_label(str(row.get("status") or "")),
        sender=member_label(sender_name, uid),
        sender_id=uid,
        visibility=(
            msg.ADM_ART_VISIBILITY_ANON if anon else msg.ADM_ART_VISIBILITY_NAMED
        ),
        count=len(file_names),
        title=title_line,
        files=files_line,
        created=format_iso_ymd_hm(str(row.get("created_at") or ""), empty="—"),
        reviewed=format_iso_ymd_hm(str(row.get("reviewed_at") or ""), empty="—"),
        reviewer=reviewer_line,
        reason_part=reason_part,
        art_ids=arts_line,
        staff_message_id=staff_mid if staff_mid else "—",
    )


def find_by_staff_message(
    store: FanpointStore, message_id: int
) -> dict[str, Any] | None:
    mid = int(message_id)
    for row in _bag(store).values():
        if not isinstance(row, dict):
            continue
        if int(row.get("staff_message_id") or 0) == mid:
            return row
    return None


def cooldown_remaining_seconds(user: dict[str, Any]) -> int:
    raw = str(user.get("art_submit_last_at") or "").strip()
    if not raw:
        return 0
    cd = int(cfg.FANPOINT_ART_SUBMIT_COOLDOWN_SECONDS)
    if cd <= 0:
        return 0
    try:
        from datetime import datetime

        stamped = datetime.fromisoformat(raw)
        if stamped.tzinfo is None:
            stamped = stamped.replace(tzinfo=now().tzinfo)
        elapsed = (now() - stamped).total_seconds()
    except ValueError:
        return 0
    left = int(cd - elapsed)
    return max(0, left)


def format_cooldown_left(seconds: int) -> str:
    sec = max(0, int(seconds))
    if sec < 60:
        return f"**{sec} 秒**"
    minutes = (sec + 59) // 60
    if minutes < 60:
        return f"だいたい **{minutes} 分**"
    hours = (minutes + 59) // 60
    return f"だいたい **{hours} 時間**"


def submit_dir(submission_id: str) -> Path:
    root = Path(cfg.FANPOINT_ART_SUBMIT_DIR)
    return root / str(submission_id)


def cleanup_files(submission_id: str) -> None:
    path = submit_dir(submission_id)
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)


def create_pending(
    store: FanpointStore,
    user_id: int,
    *,
    excluded: bool,
    title_raw: str | None,
    filename: str,
    content_type: str | None,
    raw: bytes,
    anonymous: bool = False,
) -> PrepareResult:
    """検証＋一時保存＋レコード作成（スタッフ投稿前）。"""
    if not cfg.FANPOINT_ENABLED:
        return PrepareResult(status="disabled")
    if excluded:
        return PrepareResult(status="excluded")
    if not cfg.FANPOINT_ART_SUBMIT_STAFF_CHANNEL_ID:
        return PrepareResult(status="no_staff")

    user = store.user(user_id)
    left = cooldown_remaining_seconds(user)
    if left > 0:
        return PrepareResult(status="cooldown", cooldown_left=left)

    if not raw:
        return PrepareResult(status="empty_file")

    from_zip = is_zip(filename=filename, content_type=content_type, raw=raw)
    title = (title_raw or "").strip()
    if not from_zip:
        if not title:
            return PrepareResult(status="empty_title")
        if len(title) > int(cfg.FANPOINT_ART_SUBMIT_TITLE_MAX):
            title = title[: int(cfg.FANPOINT_ART_SUBMIT_TITLE_MAX)]

    images, skipped = extract_images_from_attachment(
        raw,
        filename=filename or "upload.bin",
        content_type=content_type,
        max_files=int(cfg.FANPOINT_ART_SUBMIT_MAX_PER_COMMAND),
        max_bytes_each=int(cfg.FANPOINT_ART_MAX_BYTES),
    )
    if not images:
        return PrepareResult(status="no_images")

    sid = _alloc_id(store)
    dest_root = submit_dir(sid)
    dest_root.mkdir(parents=True, exist_ok=True)
    files_meta: list[dict[str, Any]] = []
    for idx, (name, data) in enumerate(images):
        safe = Path(name).name or f"image_{idx}.png"
        path = dest_root / f"{idx:02d}_{safe}"
        path.write_bytes(data)
        files_meta.append(
            {
                "name": safe,
                "path": path.name,
                "decision": None,  # accepted / rejected / None
            }
        )

    anon = bool(anonymous)
    row = {
        "id": sid,
        "user_id": int(user_id),
        "anonymous": anon,
        "status": STATUS_PENDING,
        "title": title if not from_zip else "",
        "from_zip": bool(from_zip),
        "files": files_meta,
        "review_index": 0,
        "skipped_on_extract": int(skipped),
        "staff_message_id": None,
        "staff_preview_cleared": False,
        "created_at": now().isoformat(),
        "reviewed_at": None,
        "reviewed_by": None,
        "reject_reason": None,
        "accepted_art_ids": [],
        "review_claimed_by": None,
        "review_claimed_at": None,
    }
    _bag(store)[sid] = row
    store.save()
    logger.info(
        "作品募集受付 id=%s user=%s files=%s zip=%s anonymous=%s",
        sid,
        user_id,
        len(files_meta),
        from_zip,
        anon,
    )
    return PrepareResult(
        status="ok",
        submission_id=sid,
        from_zip=bool(from_zip),
        image_count=len(files_meta),
        title=title if not from_zip else "",
        anonymous=anon,
    )


def claim_for_review(store: FanpointStore, submission_id: str, by: int) -> ClaimResult:
    """審査ボタン操作前の担当ロック。"""
    row = get_submission(store, submission_id)
    if row is None:
        return ClaimResult(status="gone")
    result = try_claim(row, by, pending_status=STATUS_PENDING)
    if result.status == "ok":
        store.save()
    return result


def attach_staff_message(
    store: FanpointStore, submission_id: str, message_id: int
) -> None:
    row = get_submission(store, submission_id)
    if row is None:
        return
    row["staff_message_id"] = int(message_id)
    user = store.user(int(row["user_id"]))
    user["art_submit_last_at"] = now().isoformat()
    store.save()


def abort_pending(store: FanpointStore, submission_id: str) -> None:
    """スタッフ投稿失敗時など。レコードと一時ファイルを捨てる。"""
    bag = _bag(store)
    bag.pop(str(submission_id), None)
    store.save()
    cleanup_files(submission_id)


def iter_file_paths(row: dict[str, Any]) -> list[tuple[str, Path]]:
    sid = str(row.get("id") or "")
    root = submit_dir(sid)
    out: list[tuple[str, Path]] = []
    for item in row.get("files") or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "image.png")
        rel = str(item.get("path") or "")
        path = root / rel
        if path.is_file():
            out.append((name, path))
    return out


def submission_subject_text(row: dict[str, Any]) -> str:
    """採用／却下DM向け。どの作品か分かる短い文言。"""
    if bool(row.get("from_zip")):
        names: list[str] = []
        for item in row.get("files") or []:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            if name:
                names.append(name)
        if not names:
            return "zip（中身不明）"
        if len(names) == 1:
            return names[0]
        shown = names[:5]
        extra = len(names) - len(shown)
        body = "\n".join(f"・{n}" for n in shown)
        if extra > 0:
            body += f"\n・ほか {extra} 枚"
        return f"zip（{len(names)} 枚）\n{body}"
    title = str(row.get("title") or "").strip()
    return title or "（タイトルなし）"


def zip_file_items(row: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in row.get("files") or []:
        if isinstance(item, dict):
            out.append(item)
    return out


def zip_review_index(row: dict[str, Any]) -> int:
    files = zip_file_items(row)
    if not files:
        return 0
    idx = int(row.get("review_index") or 0)
    return max(0, min(idx, len(files) - 1))


def set_zip_review_index(
    store: FanpointStore,
    submission_id: str,
    index: int,
    *,
    by: int,
) -> dict[str, Any] | None:
    row = get_submission(store, submission_id)
    if row is None or row.get("status") != STATUS_PENDING:
        return None
    claimed = assert_claimer(row, by, pending_status=STATUS_PENDING)
    if claimed.status != "ok":
        return None
    files = zip_file_items(row)
    if not files:
        return None
    row["review_index"] = max(0, min(int(index), len(files) - 1))
    store.save()
    return row


def set_zip_file_decision(
    store: FanpointStore,
    submission_id: str,
    *,
    by: int,
    decision: str,
) -> dict[str, Any] | None:
    """現在表示中の枚に accepted / rejected を付ける（担当者のみ）。"""
    if decision not in {"accepted", "rejected"}:
        return None
    row = get_submission(store, submission_id)
    if row is None or row.get("status") != STATUS_PENDING:
        return None
    claimed = assert_claimer(row, by, pending_status=STATUS_PENDING)
    if claimed.status != "ok":
        return None
    files = zip_file_items(row)
    if not files:
        return None
    idx = zip_review_index(row)
    files[idx]["decision"] = decision
    # 未決定があれば次へ進む
    nxt = next((i for i in range(idx + 1, len(files)) if not files[i].get("decision")), None)
    if nxt is None:
        nxt = next((i for i, f in enumerate(files) if not f.get("decision")), idx)
    row["review_index"] = int(nxt)
    store.save()
    return row


def zip_all_decided(row: dict[str, Any]) -> bool:
    files = zip_file_items(row)
    if not files:
        return False
    return all(str(f.get("decision") or "") in {"accepted", "rejected"} for f in files)


def zip_decision_counts(row: dict[str, Any]) -> tuple[int, int]:
    accepted = 0
    rejected = 0
    for item in zip_file_items(row):
        d = str(item.get("decision") or "")
        if d == "accepted":
            accepted += 1
        elif d == "rejected":
            rejected += 1
    return accepted, rejected


def zip_names_for_decision(row: dict[str, Any], *, decision: str) -> list[str]:
    return [
        str(item.get("name") or "").strip()
        for item in zip_file_items(row)
        if str(item.get("decision") or "") == decision and str(item.get("name") or "").strip()
    ]


def zip_subject_for_decision(row: dict[str, Any], *, decision: str) -> str:
    names = zip_names_for_decision(row, decision=decision)
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    shown = names[:8]
    extra = len(names) - len(shown)
    body = "\n".join(f"・{n}" for n in shown)
    if extra > 0:
        body += f"\n・ほか {extra} 枚"
    return body


def mark_zip_finalized(
    store: FanpointStore,
    submission_id: str,
    *,
    by: int,
    reject_reason: str | None = None,
) -> AcceptResult:
    """zip の枚ごと決定を確定。採用分だけ待機へ。全却下なら rejected。"""
    row = get_submission(store, submission_id)
    if row is None or row.get("status") != STATUS_PENDING:
        return AcceptResult(status="gone")
    claimed = assert_claimer(row, by, pending_status=STATUS_PENDING)
    if claimed.status == "busy":
        return AcceptResult(status="busy", holder_id=claimed.holder_id)
    if claimed.status != "ok":
        return AcceptResult(status="gone")
    if not zip_all_decided(row):
        return AcceptResult(status="fail")

    accepted_n, rejected_n = zip_decision_counts(row)
    author_id = int(row.get("user_id") or 0)
    art_ids: list[str] = []
    skipped = 0
    root = submit_dir(str(row.get("id") or ""))
    for item in zip_file_items(row):
        if str(item.get("decision") or "") != "accepted":
            continue
        name = str(item.get("name") or "image.png")
        rel = str(item.get("path") or "")
        path = root / rel
        if not path.is_file():
            skipped += 1
            continue
        try:
            data = path.read_bytes()
            item_title = resolve_title_for_add(
                source_filename=name,
                title=None,
                title_from_filename=True,
                from_zip=True,
            )
            entry = arts.add_waiting_bytes(
                data,
                filename=name,
                author_id=author_id,
                title=item_title,
                anonymous=bool(row.get("anonymous")),
            )
            art_ids.append(entry.id)
        except Exception:
            skipped += 1
            logger.exception("作品募集zip採用の1枚失敗 id=%s file=%s", submission_id, name)

    if accepted_n > 0 and not art_ids:
        return AcceptResult(status="fail", skipped=skipped)

    points_granted = 0
    if accepted_n == 0 and rejected_n > 0:
        row["status"] = STATUS_REJECTED
        row["reject_reason"] = (reject_reason or "").strip() or "却下"
    else:
        row["status"] = STATUS_ACCEPTED
        if rejected_n > 0:
            row["reject_reason"] = (reject_reason or "").strip() or None
        if art_ids and author_id > 0:
            from fanpoint import points as points_mod

            pts = points_mod.grant_art_accept_points(
                store,
                author_id,
                count=len(art_ids),
                created_at=str(row.get("created_at") or ""),
            )
            points_granted = int(pts)
            logger.info(
                "作品募集zip採用Pt付与 id=%s user_id=%s pts=%s",
                submission_id,
                author_id,
                pts,
            )
    row["reviewed_at"] = now().isoformat()
    row["reviewed_by"] = int(by)
    row["accepted_art_ids"] = art_ids
    clear_claim(row)
    store.save()
    cleanup_files(submission_id)
    logger.info(
        "作品募集zip確定 id=%s arts=%s accepted=%s rejected=%s skipped=%s",
        submission_id,
        art_ids,
        accepted_n,
        rejected_n,
        skipped,
    )
    return AcceptResult(
        status="ok",
        art_ids=art_ids,
        skipped=skipped,
        points_granted=points_granted,
    )


def mark_accepted(
    store: FanpointStore,
    submission_id: str,
    *,
    by: int,
) -> AcceptResult:
    row = get_submission(store, submission_id)
    if row is None or row.get("status") != STATUS_PENDING:
        return AcceptResult(status="gone")
    claimed = assert_claimer(row, by, pending_status=STATUS_PENDING)
    if claimed.status == "busy":
        return AcceptResult(status="busy", holder_id=claimed.holder_id)
    if claimed.status != "ok":
        return AcceptResult(status="gone")

    author_id = int(row.get("user_id") or 0)
    from_zip = bool(row.get("from_zip"))
    modal_title = str(row.get("title") or "").strip() or None
    art_ids: list[str] = []
    skipped = 0
    for name, path in iter_file_paths(row):
        try:
            data = path.read_bytes()
            item_title = resolve_title_for_add(
                source_filename=name,
                title=modal_title,
                title_from_filename=True if from_zip else False,
                from_zip=from_zip,
            )
            if not from_zip:
                item_title = modal_title
            entry = arts.add_waiting_bytes(
                data,
                filename=name,
                author_id=author_id,
                title=item_title,
                anonymous=bool(row.get("anonymous")),
            )
            art_ids.append(entry.id)
        except Exception:
            skipped += 1
            logger.exception("作品募集採用の1枚失敗 id=%s file=%s", submission_id, name)

    if not art_ids:
        return AcceptResult(status="fail", skipped=skipped)

    from fanpoint import points as points_mod

    pts = points_mod.grant_art_accept_points(
        store,
        author_id,
        count=len(art_ids),
        created_at=str(row.get("created_at") or ""),
    )

    row["status"] = STATUS_ACCEPTED
    row["reviewed_at"] = now().isoformat()
    row["reviewed_by"] = int(by)
    row["accepted_art_ids"] = art_ids
    clear_claim(row)
    store.save()
    cleanup_files(submission_id)
    logger.info(
        "作品募集採用 id=%s arts=%s skipped=%s pts=%s",
        submission_id,
        art_ids,
        skipped,
        pts,
    )
    return AcceptResult(
        status="ok",
        art_ids=art_ids,
        skipped=skipped,
        points_granted=int(pts),
    )


def mark_rejected(
    store: FanpointStore,
    submission_id: str,
    *,
    by: int,
    reason: str,
) -> dict[str, Any] | None:
    row = get_submission(store, submission_id)
    if row is None or row.get("status") != STATUS_PENDING:
        return None
    claimed = assert_claimer(row, by, pending_status=STATUS_PENDING)
    if claimed.status != "ok":
        return None
    row["status"] = STATUS_REJECTED
    row["reviewed_at"] = now().isoformat()
    row["reviewed_by"] = int(by)
    row["reject_reason"] = (reason or "").strip()
    clear_claim(row)
    store.save()
    cleanup_files(submission_id)
    logger.info("作品募集却下 id=%s by=%s", submission_id, by)
    return row


def _parse_iso(raw: str):
    from datetime import datetime

    stamped = datetime.fromisoformat(raw)
    if stamped.tzinfo is None:
        stamped = stamped.replace(tzinfo=now().tzinfo)
    return stamped


def list_preview_clear_candidates(
    store: FanpointStore,
    *,
    keep_days: int | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """採用／却下から keep_days 経過し、審査CHプレビュー未掃除の行。"""
    days = (
        int(cfg.FANPOINT_ART_SUBMIT_PREVIEW_KEEP_DAYS)
        if keep_days is None
        else max(0, int(keep_days))
    )
    cutoff = now().timestamp() - (days * 86400)
    out: list[dict[str, Any]] = []
    for row in _bag(store).values():
        if not isinstance(row, dict):
            continue
        if row.get("status") not in {STATUS_ACCEPTED, STATUS_REJECTED}:
            continue
        if bool(row.get("staff_preview_cleared")):
            continue
        if not int(row.get("staff_message_id") or 0):
            continue
        raw = str(row.get("reviewed_at") or row.get("created_at") or "").strip()
        if not raw:
            continue
        try:
            stamped = _parse_iso(raw)
        except ValueError:
            continue
        if stamped.timestamp() > cutoff:
            continue
        out.append(row)
        if len(out) >= max(1, int(limit)):
            break
    return out


def mark_staff_preview_cleared(store: FanpointStore, submission_id: str) -> None:
    row = get_submission(store, submission_id)
    if row is None:
        return
    row["staff_preview_cleared"] = True
    store.save()
