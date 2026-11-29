"""質問箱（送信・クールダウン・回答／却下）。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fanpoint import config as cfg
from fanpoint.points import balance, credit_balance, ensure_balance_field, spend_total
from fanpoint.review_claim import ClaimResult, assert_claimer, clear_claim, try_claim
from fanpoint.storage import FanpointStore
from fanpoint.textfmt import labeled_quote, quote_titled
from fanpoint.timeutil import format_iso_ymd_hm, now
from logging_config import get_logger

logger = get_logger(__name__)

STATUS_PENDING = "pending"
STATUS_ANSWERED = "answered"
STATUS_REJECTED = "rejected"
ANON_LABEL = "匿名"

STATUS_LABELS: dict[str, str] = {
    STATUS_PENDING: "未回答",
    STATUS_ANSWERED: "回答済み",
    STATUS_REJECTED: "却下",
}

# value → 表示ラベル（その他はモーダル入力）
REJECT_REASON_CHOICES: tuple[tuple[str, str], ...] = (
    ("inappropriate", "内容が不適切"),
    ("privacy", "個人情報・特定につながる"),
    ("unanswerable", "回答できない内容"),
    ("duplicate", "重複・すでに扱った内容"),
    ("other", "その他（自分で書く）"),
)
REJECT_REASON_OTHER = "other"


@dataclass
class SubmitResult:
    status: str  # ok / excluded / cooldown / insufficient / empty / disabled
    question_id: str | None = None
    display_name: str = ""
    anonymous: bool = True
    text: str = ""
    cost: int = 0
    cooldown_left: int = 0
    wallet: int = 0


def _questions(store: FanpointStore) -> dict[str, Any]:
    raw = store.data.setdefault("questions", {})
    if not isinstance(raw, dict):
        store.data["questions"] = {}
        return store.data["questions"]
    return raw


def _alloc_id(store: FanpointStore) -> str:
    bag = _questions(store)
    n = 1
    while f"{n:06d}" in bag:
        n += 1
    return f"{n:06d}"


def get_question(store: FanpointStore, question_id: str) -> dict[str, Any] | None:
    row = _questions(store).get(str(question_id).strip())
    return row if isinstance(row, dict) else None


def list_questions(
    store: FanpointStore,
    *,
    status: str | None = None,
    limit: int = 25,
) -> list[dict[str, Any]]:
    """新しい順。status 指定時はその状態のみ。"""
    rows: list[dict[str, Any]] = []
    for row in _questions(store).values():
        if not isinstance(row, dict):
            continue
        if status and str(row.get("status") or "") != status:
            continue
        rows.append(row)
    rows.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return rows[: max(0, int(limit))]


def find_by_staff_message(store: FanpointStore, message_id: int) -> dict[str, Any] | None:
    mid = int(message_id)
    for row in _questions(store).values():
        if not isinstance(row, dict):
            continue
        if int(row.get("staff_message_id") or 0) == mid:
            return row
    return None


def is_anonymous(row: dict[str, Any]) -> bool:
    if "anonymous" in row:
        return bool(row.get("anonymous"))
    return str(row.get("display_name") or ANON_LABEL) == ANON_LABEL


def public_display(row: dict[str, Any]) -> str:
    """公開・スタッフ文面の名前欄。匿名 or メンション。"""
    if is_anonymous(row):
        return ANON_LABEL
    uid = int(row.get("user_id") or 0)
    return f"<@{uid}>" if uid else "メンバー"


def public_from_label(row: dict[str, Any]) -> str:
    """手紙見出し用。匿名 or <@id>（引用内でもメンション表記）。"""
    return public_display(row)


def letter_question_block(who: str, text: str) -> str:
    """引用太字見出し＋引用本文。"""
    from fanpoint import messages as msg

    title = msg.MSG_QUESTION_LETTER_TITLE.format(who=who)
    return quote_titled(title, text)


def answer_block(text: str) -> str:
    from fanpoint import messages as msg

    return labeled_quote(msg.MSG_QUESTION_ANSWER_LABEL, text)


def reason_block(text: str) -> str:
    from fanpoint import messages as msg

    return labeled_quote(msg.MSG_QUESTION_REASON_LABEL, text)


def status_label(status: str | None) -> str:
    key = str(status or "").strip()
    return STATUS_LABELS.get(key, key or "—")


def member_label(name: str | None, user_id: int | None) -> str:
    """送信者／回答者表示: 名前（メンバーID）。"""
    uid = int(user_id or 0)
    label = (name or "").strip() or (f"ユーザー{uid}" if uid else "不明")
    if not uid:
        return label
    return f"{label}（{uid}）"


def format_question_line(row: dict[str, Any], *, sender_name: str | None = None) -> str:
    qid = str(row.get("id") or "?")
    st = status_label(str(row.get("status") or ""))
    text = str(row.get("text") or "").replace("\n", " ")
    if len(text) > 40:
        text = text[:39] + "…"
    uid = int(row.get("user_id") or 0)
    cost = int(row.get("cost_charged") or 0)
    sender = member_label(sender_name, uid)
    return f"`{qid}` [{st}] {sender} / {cost}Pt — {text}"


def format_question_detail(
    row: dict[str, Any],
    *,
    sender_name: str | None = None,
    answerer_name: str | None = None,
) -> str:
    qid = str(row.get("id") or "?")
    reason = str(row.get("reject_reason") or "").strip()
    who = public_from_label(row)
    reason_part = f"\n{reason_block(reason)}\n" if reason else ""
    uid = int(row.get("user_id") or 0)
    answer_by = row.get("answer_by")
    answer_uid = int(answer_by) if answer_by not in (None, "") else 0
    answerer_line = (
        member_label(answerer_name, answer_uid) if answer_uid else "—"
    )
    return (
        f"質問 `{qid}`\n"
        f"状態: {status_label(str(row.get('status') or ''))}\n"
        f"送信者: {member_label(sender_name, uid)}\n"
        f"公開名: {public_display(row)}\n"
        f"課金: {int(row.get('cost_charged') or 0)} Pt\n"
        f"作成: {format_iso_ymd_hm(str(row.get('created_at') or ''))}\n"
        f"回答者: {answerer_line}\n"
        f"回答日時: {format_iso_ymd_hm(str(row.get('answered_at') or ''))}\n"
        f"{reason_part}"
        f"\n"
        f"{letter_question_block(who, str(row.get('text') or '—'))}\n"
        f"\n"
        f"{answer_block(str(row.get('answer_text') or '—'))}"
    )


def format_cooldown_left(seconds: int) -> str:
    """ユーザー向けの残り時間文言。"""
    sec = max(0, int(seconds))
    if sec < 60:
        return f"**{sec} 秒**"
    minutes = (sec + 59) // 60
    if minutes < 60:
        return f"だいたい **{minutes} 分**"
    hours = (minutes + 59) // 60
    return f"だいたい **{hours} 時間**"


def cooldown_remaining_seconds(user: dict[str, Any]) -> int:
    last = str(user.get("question_last_at") or "").strip()
    if not last:
        return 0
    cd = int(cfg.FANPOINT_QUESTION_COOLDOWN_SECONDS)
    if cd <= 0:
        return 0
    try:
        from datetime import datetime

        stamped = datetime.fromisoformat(last)
        if stamped.tzinfo is None:
            stamped = stamped.replace(tzinfo=now().tzinfo)
        elapsed = (now() - stamped).total_seconds()
    except ValueError:
        return 0
    left = int(cd - elapsed)
    return max(0, left)


def can_answer_member(member: Any) -> bool:
    """管理ロール or 回答ロール。"""
    if member is None:
        return False
    perms = getattr(member, "guild_permissions", None)
    if perms is not None and getattr(perms, "manage_guild", False):
        return True
    role_ids = {r.id for r in getattr(member, "roles", []) or []}
    if cfg.HUB_ADMIN_ROLE_IDS and (role_ids & set(cfg.HUB_ADMIN_ROLE_IDS)):
        return True
    if not cfg.HUB_ADMIN_ROLE_IDS and perms is not None and getattr(perms, "administrator", False):
        return True
    if cfg.FANPOINT_ADMIN_ROLE_IDS and (role_ids & set(cfg.FANPOINT_ADMIN_ROLE_IDS)):
        return True
    if cfg.FANPOINT_QUESTION_ANSWER_ROLE_IDS and (role_ids & set(cfg.FANPOINT_QUESTION_ANSWER_ROLE_IDS)):
        return True
    return False


def prepare_submit(
    store: FanpointStore,
    user_id: int,
    *,
    anonymous: bool,
    text_raw: str | None,
    excluded: bool,
    display_name: str | None = None,
) -> SubmitResult:
    """検証のみ。課金・保存は commit_submit。"""
    if not cfg.FANPOINT_ENABLED:
        return SubmitResult(status="disabled")
    if excluded:
        return SubmitResult(status="excluded")
    text = (text_raw or "").strip()
    if not text:
        return SubmitResult(status="empty")
    if len(text) > cfg.FANPOINT_QUESTION_TEXT_MAX:
        text = text[: cfg.FANPOINT_QUESTION_TEXT_MAX]
    if anonymous:
        shown = ANON_LABEL
    else:
        shown = (display_name or "").strip() or "メンバー"
        if len(shown) > cfg.FANPOINT_QUESTION_NAME_MAX:
            shown = shown[: cfg.FANPOINT_QUESTION_NAME_MAX]
    user = store.user(user_id)
    left = cooldown_remaining_seconds(user)
    if left > 0:
        return SubmitResult(status="cooldown", cooldown_left=left)
    used_free = bool(user.get("question_used_free"))
    cost = 0 if not used_free else max(0, int(cfg.FANPOINT_QUESTION_COST))
    _, wallet = balance(store, user_id)
    if cost > 0 and wallet < cost:
        return SubmitResult(status="insufficient", cost=cost, wallet=wallet)
    return SubmitResult(
        status="ok",
        display_name=shown,
        anonymous=bool(anonymous),
        text=text,
        cost=cost,
        wallet=wallet,
    )


def commit_submit(
    store: FanpointStore,
    user_id: int,
    *,
    anonymous: bool,
    display_name: str,
    text: str,
    cost: int,
) -> SubmitResult:
    """残Pt減算＋レコード作成（スタッフ投稿前）。失敗時は呼び出し側で refund_submit。"""
    if cost > 0 and not spend_total(store, user_id, cost, save=False):
        _, wallet = balance(store, user_id)
        return SubmitResult(status="insufficient", cost=cost, wallet=wallet)
    qid = _alloc_id(store)
    anon = bool(anonymous)
    row = {
        "id": qid,
        "user_id": int(user_id),
        "anonymous": anon,
        "display_name": ANON_LABEL if anon else display_name,
        "text": text,
        "cost_charged": int(cost),
        "status": STATUS_PENDING,
        "staff_message_id": None,
        "public_message_id": None,
        "created_at": now().isoformat(),
        "answered_at": None,
        "answer_text": None,
        "answer_by": None,
        "reject_reason": None,
        "review_claimed_by": None,
        "review_claimed_at": None,
    }
    _questions(store)[qid] = row
    store.save()
    logger.info("質問箱送信 id=%s user=%s cost=%s anon=%s", qid, user_id, cost, anon)
    return SubmitResult(
        status="ok",
        question_id=qid,
        display_name=row["display_name"],
        anonymous=anon,
        text=text,
        cost=cost,
    )


def attach_staff_message(store: FanpointStore, question_id: str, message_id: int) -> None:
    row = get_question(store, question_id)
    if row is None:
        return
    row["staff_message_id"] = int(message_id)
    user = store.user(int(row["user_id"]))
    ensure_balance_field(user)
    user["question_used_free"] = True
    user["question_last_at"] = now().isoformat()
    store.save()


def refund_submit(store: FanpointStore, question_id: str) -> None:
    """スタッフ投稿失敗時: レコード削除＋有料分返金。"""
    row = get_question(store, question_id)
    if row is None:
        return
    cost = int(row.get("cost_charged") or 0)
    uid = int(row.get("user_id") or 0)
    _questions(store).pop(str(question_id), None)
    if cost > 0 and uid:
        credit_balance(store, uid, cost, save=False)
    store.save()
    logger.warning("質問箱送信ロールバック id=%s cost=%s", question_id, cost)


def claim_for_review(store: FanpointStore, question_id: str, by: int) -> ClaimResult:
    """回答／却下操作前の担当ロック。await の前に呼ぶこと。"""
    row = get_question(store, question_id)
    if row is None:
        return ClaimResult(status="gone")
    result = try_claim(row, by, pending_status=STATUS_PENDING)
    if result.status == "ok":
        store.save()
    return result


def mark_answered(
    store: FanpointStore,
    question_id: str,
    *,
    answer_text: str,
    answer_by: int,
    public_message_id: int,
) -> dict[str, Any] | None:
    row = get_question(store, question_id)
    if row is None or row.get("status") != STATUS_PENDING:
        return None
    claimed = assert_claimer(row, answer_by, pending_status=STATUS_PENDING)
    if claimed.status != "ok":
        return None
    row["status"] = STATUS_ANSWERED
    row["answer_text"] = answer_text
    row["answer_by"] = int(answer_by)
    row["answered_at"] = now().isoformat()
    row["public_message_id"] = int(public_message_id)
    clear_claim(row)
    store.save()
    logger.info("質問箱回答 id=%s by=%s", question_id, answer_by)
    return row


def mark_rejected(
    store: FanpointStore,
    question_id: str,
    *,
    by: int,
    reason: str,
) -> dict[str, Any] | None:
    row = get_question(store, question_id)
    if row is None or row.get("status") != STATUS_PENDING:
        return None
    claimed = assert_claimer(row, by, pending_status=STATUS_PENDING)
    if claimed.status != "ok":
        return None
    cost = int(row.get("cost_charged") or 0)
    uid = int(row.get("user_id") or 0)
    row["status"] = STATUS_REJECTED
    row["answered_at"] = now().isoformat()
    row["answer_by"] = int(by)
    row["reject_reason"] = str(reason or "").strip()[:500]
    clear_claim(row)
    if cost > 0 and uid:
        credit_balance(store, uid, cost, save=False)
    store.save()
    logger.info("質問箱却下 id=%s by=%s refund=%s", question_id, by, cost)
    return row

