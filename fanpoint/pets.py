"""ペット写真ガチャ（A: ガチャ／所持／スキャン、B: 待機・月次・保存期限）。"""

from __future__ import annotations

import hashlib
import json
import random
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import discord

from fanpoint import config as cfg
from fanpoint.gacha_common import (
    IMAGE_EXTS as _IMAGE_EXTS,
    INDEX_NAME as _INDEX_NAME,
    STATE_GACHA,
    STATE_SAVE_UNTIL,
    STATE_WAITING,
    alloc_id as _alloc_id,
    bump_next_id as _bump_next_id,
    compute_save_until as _compute_save_until_days,
    empty_index,
    ensure_promote_month as _ensure_promote_month,
    format_obtained_ja,
    format_save_until_ja,
    is_image_path as _is_image,
    remaining_promote_quota as _remaining_promote_quota_of,
    save_until_urgent,
    write_jpeg_thumbnail,
)
from fanpoint.gacha_filename import build_storage_name, rename_storage_file
from fanpoint.points import balance, spend_total
from fanpoint.storage import FanpointStore
from fanpoint.timeutil import month_key, now, tz
from logging_config import get_logger

logger = get_logger(__name__)

_lock = threading.RLock()
_ID_RE = re.compile(r"^(\d{10})$")

# 連打防止（プロセス内）。再起動で消えてよい
_gacha_cooldown_until: dict[int, float] = {}


@dataclass(frozen=True)
class PetEntry:
    id: str
    file: str
    display_name: str | None
    state: str
    promoted_at: str | None
    queued_at: str | None = None
    save_until: str | None = None

    @property
    def path(self) -> Path:
        return cfg.FANPOINT_PET_DIR / self.file

    def label(self) -> str:
        name = (self.display_name or "").strip()
        return name if name else f"#{self.id}"


@dataclass
class PromoteResult:
    promoted_ids: list[str] = field(default_factory=list)
    retired_ids: list[str] = field(default_factory=list)
    save_until_iso: str | None = None
    remaining_quota: int = 0
    error: str | None = None


@dataclass
class RetireResult:
    pet_id: str
    mode: str  # deleted / save_until / already / missing / not_gacha
    save_until_iso: str | None = None
    owner_ids: list[int] = field(default_factory=list)


@dataclass
class DeleteResult:
    pet_id: str
    mode: str  # deleted / need_force / save_until / missing / already
    save_until_iso: str | None = None
    owner_ids: list[int] = field(default_factory=list)


@dataclass
class PurgeResult:
    removed_pet_ids: list[str] = field(default_factory=list)
    dm_targets: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class PetStats:
    gacha: int
    waiting: int
    save_until: int
    promote_month: str
    promote_used: int
    promote_remaining: int
    dm_fail_count: int


def index_path() -> Path:
    return cfg.FANPOINT_PET_DIR / _INDEX_NAME


def _default_index() -> dict[str, Any]:
    return empty_index()


def load_index() -> dict[str, Any]:
    path = index_path()
    with _lock:
        if not path.exists():
            return _default_index()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("root not dict")
            data = _default_index()
            data.update(raw)
            if not isinstance(data.get("entries"), dict):
                data["entries"] = {}
            if not isinstance(data.get("gacha_order"), list):
                data["gacha_order"] = []
            if not isinstance(data.get("waiting_order"), list):
                data["waiting_order"] = []
            if not isinstance(data.get("dms"), list):
                data["dms"] = []
            if not isinstance(data.get("dm_fail_log"), list):
                data["dm_fail_log"] = []
            try:
                data["next_id"] = max(1, int(data.get("next_id") or 1))
            except (TypeError, ValueError):
                data["next_id"] = 1
            try:
                data["promote_count"] = max(0, int(data.get("promote_count") or 0))
            except (TypeError, ValueError):
                data["promote_count"] = 0
            data["promote_month"] = str(data.get("promote_month") or "")
            return data
        except Exception:
            logger.exception("ペット index の読み込みに失敗しました code=FP-PET-INDEX-01")
            return _default_index()


def save_index(data: dict[str, Any]) -> None:
    with _lock:
        cfg.FANPOINT_PET_DIR.mkdir(parents=True, exist_ok=True)
        path = index_path()
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)


def _entry_from_row(pet_id: str, row: dict[str, Any]) -> PetEntry | None:
    file_name = str(row.get("file") or "").strip()
    if not file_name:
        return None
    state = str(row.get("state") or STATE_GACHA).strip() or STATE_GACHA
    display = row.get("display_name")
    display_s = str(display).strip() if display else None
    promoted = row.get("promoted_at")
    queued = row.get("queued_at")
    save_until = row.get("save_until")
    return PetEntry(
        id=pet_id,
        file=file_name,
        display_name=display_s or None,
        state=state,
        promoted_at=str(promoted) if promoted else None,
        queued_at=str(queued) if queued else None,
        save_until=str(save_until) if save_until else None,
    )


def get_entry(pet_id: str, index: dict[str, Any] | None = None) -> PetEntry | None:
    data = index if index is not None else load_index()
    row = (data.get("entries") or {}).get(str(pet_id).strip())
    if not isinstance(row, dict):
        return None
    return _entry_from_row(str(pet_id).strip(), row)


def gacha_entries(index: dict[str, Any] | None = None) -> list[PetEntry]:
    data = index if index is not None else load_index()
    entries = data.get("entries") or {}
    out: list[PetEntry] = []
    for pet_id in data.get("gacha_order") or []:
        pid = str(pet_id)
        row = entries.get(pid)
        if not isinstance(row, dict):
            continue
        if str(row.get("state") or "") != STATE_GACHA:
            continue
        item = _entry_from_row(pid, row)
        if item is None or not item.path.is_file():
            continue
        out.append(item)
    return out


def waiting_entries(index: dict[str, Any] | None = None) -> list[PetEntry]:
    data = index if index is not None else load_index()
    entries = data.get("entries") or {}
    out: list[PetEntry] = []
    for pet_id in data.get("waiting_order") or []:
        pid = str(pet_id)
        row = entries.get(pid)
        if not isinstance(row, dict):
            continue
        if str(row.get("state") or "") != STATE_WAITING:
            continue
        item = _entry_from_row(pid, row)
        if item is None or not item.path.is_file():
            continue
        out.append(item)
    return out


def admin_pool_entries(scope: str, index: dict[str, Any] | None = None) -> list[PetEntry]:
    """運営一覧用。gacha=排出中＋保存期限待ち、waiting=待機。"""
    data = index if index is not None else load_index()
    entries = data.get("entries") or {}
    if scope == "waiting":
        order = list(data.get("waiting_order") or [])
        want = {STATE_WAITING}
    else:
        order = list(data.get("gacha_order") or [])
        want = {STATE_GACHA, STATE_SAVE_UNTIL}
    out: list[PetEntry] = []
    for pet_id in order:
        pid = str(pet_id)
        row = entries.get(pid)
        if not isinstance(row, dict):
            continue
        if str(row.get("state") or "") not in want:
            continue
        item = _entry_from_row(pid, row)
        if item is None:
            continue
        out.append(item)
    return out


def ensure_pet_fields(user: dict[str, Any]) -> None:
    if "pets_owned" not in user or not isinstance(user.get("pets_owned"), list):
        user["pets_owned"] = []


def owned_records(user: dict[str, Any]) -> list[dict[str, Any]]:
    ensure_pet_fields(user)
    out: list[dict[str, Any]] = []
    for row in user["pets_owned"]:
        if not isinstance(row, dict):
            continue
        pid = str(row.get("id") or "").strip()
        if not pid:
            continue
        out.append({"id": pid, "obtained_at": str(row.get("obtained_at") or "")})
    return out


def owned_ids(user: dict[str, Any]) -> set[str]:
    return {r["id"] for r in owned_records(user)}


def take_from_user(store: FanpointStore, user_id: int, pet_id: str) -> tuple[bool, str]:
    """ユーザー1人からペット所持だけ外す（プールのペット自体は残す）。"""
    pid = str(pet_id or "").strip()
    if not pid:
        return False, "not_found"
    user = store.user(user_id)
    ensure_pet_fields(user)
    if pid not in owned_ids(user):
        return False, "not_owned"
    user["pets_owned"] = [
        row
        for row in user["pets_owned"]
        if not (isinstance(row, dict) and str(row.get("id") or "") == pid)
    ]
    store.save()
    logger.info("ペット所持回収 pet=%s user=%s", pid, user_id)
    return True, "ok"


def owners_of(store: FanpointStore, pet_id: str) -> list[int]:
    pid = str(pet_id).strip()
    out: list[int] = []
    for uid_s, user in (store.data.get("users") or {}).items():
        if not isinstance(user, dict):
            continue
        if pid in owned_ids(user):
            try:
                out.append(int(uid_s))
            except (TypeError, ValueError):
                continue
    out.sort()
    return out


def compute_save_until(from_dt: datetime | None = None) -> datetime:
    """排出停止日から SAVE_UNTIL_DAYS 日後の 23:59（JST）。"""
    return _compute_save_until_days(int(cfg.FANPOINT_PET_SAVE_UNTIL_DAYS), from_dt)


def remaining_promote_quota(index: dict[str, Any] | None = None) -> int:
    data = index if index is not None else load_index()
    return _remaining_promote_quota_of(data, int(cfg.FANPOINT_PET_MONTHLY_PROMOTE_MAX))


def scan_pet_dir() -> int:
    """未登録画像を取り込みガチャ側へ。追加件数を返す。"""
    root = cfg.FANPOINT_PET_DIR
    root.mkdir(parents=True, exist_ok=True)
    data = load_index()
    entries: dict[str, Any] = data.setdefault("entries", {})
    order: list[str] = list(data.get("gacha_order") or [])
    known_files = {
        str(row.get("file") or "")
        for row in entries.values()
        if isinstance(row, dict)
    }
    candidates = sorted(
        (p for p in root.iterdir() if _is_image(p) and p.name != _INDEX_NAME),
        key=lambda p: p.name.lower(),
    )
    added = 0
    for path in candidates:
        if path.name in known_files:
            continue
        try:
            if path.stat().st_size > cfg.FANPOINT_PET_MAX_BYTES:
                logger.warning("ペット画像が大きすぎるためスキップ: %s", path.name)
                continue
        except OSError:
            continue
        stem = path.stem
        m = _ID_RE.match(stem)
        if m and m.group(1) not in entries:
            pet_id = m.group(1)
            dest = path
        else:
            pet_id = _alloc_id(data)
            dest = root / f"{pet_id}{path.suffix.lower()}"
            if dest.exists() and dest.resolve() != path.resolve():
                while dest.exists():
                    pet_id = _alloc_id(data)
                    dest = root / f"{pet_id}{path.suffix.lower()}"
            if dest.resolve() != path.resolve():
                path.replace(dest)
        promoted = now().isoformat()
        entries[pet_id] = {
            "id": pet_id,
            "file": dest.name,
            "display_name": None,
            "state": STATE_GACHA,
            "queued_at": None,
            "promoted_at": promoted,
            "save_until": None,
        }
        if pet_id not in order:
            order.append(pet_id)
        known_files.add(dest.name)
        added += 1
        logger.info("ペットをガチャ側へ取り込み id=%s file=%s", pet_id, dest.name)
    data["entries"] = entries
    data["gacha_order"] = order
    _bump_next_id(data)
    save_index(data)
    return added


def add_waiting_bytes(
    raw: bytes,
    *,
    filename: str,
    content_type: str | None = None,
    title: str | None = None,
) -> PetEntry:
    """待機キューへ1枚追加。title があれば表示名とファイル名に反映。"""
    if len(raw) > int(cfg.FANPOINT_PET_MAX_BYTES):
        raise ValueError("file_too_large")
    suffix = Path(filename or "").suffix.lower()
    if suffix not in _IMAGE_EXTS:
        ctype = (content_type or "").split(";")[0].strip().lower()
        suffix = {
            "image/jpeg": ".jpg",
            "image/jpg": ".jpg",
            "image/png": ".png",
            "image/webp": ".webp",
            "image/gif": ".gif",
        }.get(ctype, "")
    if suffix not in _IMAGE_EXTS:
        raise ValueError("not_image")

    cleaned_title = (title or "").strip() or None
    root = cfg.FANPOINT_PET_DIR
    root.mkdir(parents=True, exist_ok=True)
    data = load_index()
    entries: dict[str, Any] = data.setdefault("entries", {})
    if cleaned_title:
        from fanpoint.shop_catalog import allocate_unique_label

        existing = [
            str(r.get("display_name") or "")
            for r in entries.values()
            if isinstance(r, dict)
        ]
        cleaned_title = allocate_unique_label(existing, cleaned_title, max_len=64)
    waiting: list[str] = list(data.get("waiting_order") or [])
    pet_id = _alloc_id(data)
    dest = root / build_storage_name(pet_id, suffix, cleaned_title)
    while dest.exists():
        pet_id = _alloc_id(data)
        dest = root / build_storage_name(pet_id, suffix, cleaned_title)
    dest.write_bytes(raw)
    queued = now().isoformat()
    entries[pet_id] = {
        "id": pet_id,
        "file": dest.name,
        "display_name": cleaned_title,
        "state": STATE_WAITING,
        "queued_at": queued,
        "promoted_at": None,
        "save_until": None,
    }
    waiting.append(pet_id)
    data["entries"] = entries
    data["waiting_order"] = waiting
    _bump_next_id(data)
    save_index(data)
    logger.info("ペットを待機へ追加 id=%s file=%s", pet_id, dest.name)
    return get_entry(pet_id, data)  # type: ignore[return-value]


def set_display_name(pet_id: str, name: str | None) -> PetEntry | None:
    data = load_index()
    pid = str(pet_id).strip()
    row = (data.get("entries") or {}).get(pid)
    if not isinstance(row, dict):
        return None
    cleaned = (name or "").strip() or None
    if cleaned:
        from fanpoint.shop_catalog import allocate_unique_label

        existing = [
            str(r.get("display_name") or "")
            for eid, r in (data.get("entries") or {}).items()
            if isinstance(r, dict) and str(eid) != pid
        ]
        cleaned = allocate_unique_label(existing, cleaned, max_len=64)
    old_file = str(row.get("file") or "").strip()
    row["display_name"] = cleaned
    if old_file:
        try:
            new_file = rename_storage_file(cfg.FANPOINT_PET_DIR, old_file, pid, cleaned)
            row["file"] = new_file
            # サムネは ID 基準なのでファイル名変更後に再生成させる（mtime）
            thumb = _thumbs_dir() / f"{pid}_{cfg.FANPOINT_PET_THUMB_MAX_PX}.jpg"
            if thumb.is_file():
                try:
                    thumb.unlink()
                except OSError:
                    pass
        except OSError:
            logger.warning("ペット表示名変更時のリネームに失敗しました id=%s", pid, exc_info=True)
    _clear_framed_for(pid)
    save_index(data)
    return _entry_from_row(pid, row)


def _remove_file_and_thumb(entry: PetEntry) -> None:
    try:
        if entry.path.is_file():
            entry.path.unlink()
    except OSError:
        logger.warning("ペットファイル削除失敗 id=%s", entry.id, exc_info=True)
    thumb = thumbnail_path_for(entry)
    try:
        if thumb.is_file():
            thumb.unlink()
    except OSError:
        pass
    _clear_framed_for(entry.id)


def _strip_ownership(store: FanpointStore, pet_id: str) -> int:
    pid = str(pet_id).strip()
    n = 0
    for user in (store.data.get("users") or {}).values():
        if not isinstance(user, dict):
            continue
        ensure_pet_fields(user)
        before = len(user["pets_owned"])
        user["pets_owned"] = [
            row
            for row in user["pets_owned"]
            if isinstance(row, dict) and str(row.get("id") or "") != pid
        ]
        if len(user["pets_owned"]) != before:
            n += 1
    if n:
        store.save()
    return n


def _drop_from_orders(data: dict[str, Any], pet_id: str) -> None:
    pid = str(pet_id)
    data["gacha_order"] = [x for x in (data.get("gacha_order") or []) if str(x) != pid]
    data["waiting_order"] = [x for x in (data.get("waiting_order") or []) if str(x) != pid]


def _hard_delete(store: FanpointStore, pet_id: str, data: dict[str, Any]) -> None:
    """index・ファイル・所持を即削除。DM 記録は take_dm_records_for_pets で別途。"""
    pid = str(pet_id).strip()
    row = (data.get("entries") or {}).get(pid)
    entry = _entry_from_row(pid, row) if isinstance(row, dict) else None
    if entry is not None:
        _remove_file_and_thumb(entry)
    if isinstance(data.get("entries"), dict):
        data["entries"].pop(pid, None)
    _drop_from_orders(data, pid)
    _strip_ownership(store, pid)


def record_dm(
    *,
    user_id: int,
    pet_id: str,
    channel_id: int,
    message_id: int,
) -> None:
    data = load_index()
    dms: list[dict[str, Any]] = [d for d in (data.get("dms") or []) if isinstance(d, dict)]
    dms.append(
        {
            "user_id": int(user_id),
            "pet_id": str(pet_id),
            "channel_id": int(channel_id),
            "message_id": int(message_id),
            "created_at": now().isoformat(),
        }
    )
    # ユーザーあたり FIFO
    by_user: dict[int, list[dict[str, Any]]] = {}
    kept: list[dict[str, Any]] = []
    for row in dms:
        try:
            uid = int(row.get("user_id"))
        except (TypeError, ValueError):
            continue
        by_user.setdefault(uid, []).append(row)
    limit = int(cfg.FANPOINT_PET_DM_ID_MAX)
    for uid, rows in by_user.items():
        if len(rows) > limit:
            rows = rows[-limit:]
        kept.extend(rows)
    data["dms"] = kept
    save_index(data)


def record_dm_failure(*, user_id: int, pet_id: str, reason: str) -> None:
    data = load_index()
    log: list[dict[str, Any]] = [d for d in (data.get("dm_fail_log") or []) if isinstance(d, dict)]
    log.append(
        {
            "user_id": int(user_id),
            "pet_id": str(pet_id),
            "reason": (reason or "")[:200],
            "at": now().isoformat(),
        }
    )
    data["dm_fail_log"] = log[-200:]
    save_index(data)


def take_dm_records_for_pets(pet_ids: list[str]) -> list[dict[str, Any]]:
    """指定ペットの DM 記録を取り出し index から外す。"""
    want = {str(p) for p in pet_ids}
    data = load_index()
    dms = [d for d in (data.get("dms") or []) if isinstance(d, dict)]
    related = [d for d in dms if str(d.get("pet_id") or "") in want]
    data["dms"] = [d for d in dms if str(d.get("pet_id") or "") not in want]
    save_index(data)
    return related


def _begin_save_until(
    store: FanpointStore,
    data: dict[str, Any],
    pet_id: str,
    *,
    save_until: datetime | None = None,
) -> RetireResult:
    pid = str(pet_id).strip()
    row = (data.get("entries") or {}).get(pid)
    if not isinstance(row, dict):
        return RetireResult(pet_id=pid, mode="missing")
    state = str(row.get("state") or "")
    if state == STATE_SAVE_UNTIL:
        return RetireResult(
            pet_id=pid,
            mode="already",
            save_until_iso=str(row.get("save_until") or None),
            owner_ids=owners_of(store, pid),
        )
    if state == STATE_WAITING:
        return RetireResult(pet_id=pid, mode="not_gacha")
    owners = owners_of(store, pid)
    if not owners:
        _hard_delete(store, pid, data)
        return RetireResult(pet_id=pid, mode="deleted", owner_ids=[])
    until = save_until or compute_save_until()
    row["state"] = STATE_SAVE_UNTIL
    row["save_until"] = until.isoformat()
    # waiting からは出ない。gacha_order には残して運営一覧で見える
    data.setdefault("waiting_order", [])
    data["waiting_order"] = [x for x in data["waiting_order"] if str(x) != pid]
    return RetireResult(
        pet_id=pid,
        mode="save_until",
        save_until_iso=until.isoformat(),
        owner_ids=owners,
    )


def retire_pet(store: FanpointStore, pet_id: str) -> RetireResult:
    data = load_index()
    result = _begin_save_until(store, data, pet_id)
    save_index(data)
    return result


def delete_pet(store: FanpointStore, pet_id: str, *, force: bool = False) -> DeleteResult:
    data = load_index()
    pid = str(pet_id).strip()
    row = (data.get("entries") or {}).get(pid)
    if not isinstance(row, dict):
        return DeleteResult(pet_id=pid, mode="missing")
    state = str(row.get("state") or "")
    owners = owners_of(store, pid)
    if state == STATE_WAITING:
        _hard_delete(store, pid, data)
        save_index(data)
        return DeleteResult(pet_id=pid, mode="deleted", owner_ids=[])
    if state == STATE_SAVE_UNTIL:
        if not force:
            return DeleteResult(
                pet_id=pid,
                mode="need_force",
                save_until_iso=str(row.get("save_until") or None),
                owner_ids=owners,
            )
        _hard_delete(store, pid, data)
        save_index(data)
        return DeleteResult(pet_id=pid, mode="deleted", owner_ids=owners)
    # gacha
    if owners and not force:
        # 所持ありは保存期限フロー（force なし）
        result = _begin_save_until(store, data, pid)
        save_index(data)
        if result.mode == "save_until":
            return DeleteResult(
                pet_id=pid,
                mode="save_until",
                save_until_iso=result.save_until_iso,
                owner_ids=result.owner_ids,
            )
        if result.mode == "deleted":
            return DeleteResult(pet_id=pid, mode="deleted", owner_ids=[])
        return DeleteResult(pet_id=pid, mode=result.mode, owner_ids=result.owner_ids)
    _hard_delete(store, pid, data)
    save_index(data)
    return DeleteResult(pet_id=pid, mode="deleted", owner_ids=owners)


def promote_from_waiting(
    store: FanpointStore,
    *,
    count: int | None = None,
    consume_quota: bool = True,
) -> PromoteResult:
    """待機の古い順からガチャへ。

    count 未指定: 月次枠消費時は残枠いっぱい。枠無視時は待機すべて。
    """
    data = load_index()
    _ensure_promote_month(data)
    remaining = remaining_promote_quota(data)
    if consume_quota and remaining <= 0:
        save_index(data)
        return PromoteResult(remaining_quota=0, error="quota_exhausted")
    waiting = waiting_entries(data)
    if not waiting:
        save_index(data)
        return PromoteResult(remaining_quota=remaining, error="waiting_empty")
    if count is None:
        n = remaining if consume_quota else len(waiting)
    else:
        n = max(0, int(count))
    if consume_quota:
        n = min(n, remaining, len(waiting))
    else:
        n = min(n, len(waiting))
    if n <= 0:
        save_index(data)
        return PromoteResult(remaining_quota=remaining, error="quota_exhausted")

    promoted: list[str] = []
    entries = data.setdefault("entries", {})
    gacha_order: list[str] = list(data.get("gacha_order") or [])
    waiting_order: list[str] = list(data.get("waiting_order") or [])
    promoted_at = now().isoformat()
    for entry in waiting[:n]:
        row = entries.get(entry.id)
        if not isinstance(row, dict):
            continue
        row["state"] = STATE_GACHA
        row["promoted_at"] = promoted_at
        row["save_until"] = None
        if entry.id not in gacha_order:
            gacha_order.append(entry.id)
        waiting_order = [x for x in waiting_order if str(x) != entry.id]
        promoted.append(entry.id)
    data["gacha_order"] = gacha_order
    data["waiting_order"] = waiting_order
    if consume_quota:
        data["promote_count"] = int(data.get("promote_count") or 0) + len(promoted)

    # 100超過 → 古い順に保存期限
    retired: list[str] = []
    save_until_iso: str | None = None
    active = [pid for pid in gacha_order if str((entries.get(pid) or {}).get("state") or "") == STATE_GACHA]
    overflow = len(active) - int(cfg.FANPOINT_PET_POOL_MAX)
    if overflow > 0:
        until = compute_save_until()
        save_until_iso = until.isoformat()
        for pid in list(active):
            if overflow <= 0:
                break
            result = _begin_save_until(store, data, pid, save_until=until)
            if result.mode == "save_until":
                retired.append(pid)
                overflow -= 1
            elif result.mode == "deleted":
                retired.append(pid)
                overflow -= 1
                # gacha_order が _hard_delete で更新済み
                gacha_order = list(data.get("gacha_order") or [])
                entries = data.setdefault("entries", {})

    save_index(data)
    return PromoteResult(
        promoted_ids=promoted,
        retired_ids=retired,
        save_until_iso=save_until_iso,
        remaining_quota=remaining_promote_quota(data),
    )


def run_monthly_promote(store: FanpointStore) -> PromoteResult:
    """月次投入（残枠ぶん）。"""
    return promote_from_waiting(store, count=None, consume_quota=True)


def purge_expired(store: FanpointStore, *, ref: datetime | None = None) -> PurgeResult:
    """保存期限を過ぎたペットを所持・ファイルから削除。"""
    data = load_index()
    entries = data.get("entries") or {}
    ref_dt = ref or now()
    expired: list[str] = []
    for pid, row in list(entries.items()):
        if not isinstance(row, dict):
            continue
        if str(row.get("state") or "") != STATE_SAVE_UNTIL:
            continue
        raw = row.get("save_until")
        if not raw:
            continue
        try:
            until = datetime.fromisoformat(str(raw))
            if until.tzinfo is None:
                until = until.replace(tzinfo=tz())
        except Exception:
            continue
        if ref_dt > until:
            expired.append(str(pid))
    for pid in expired:
        _hard_delete(store, pid, data)
    dm_targets: list[dict[str, Any]] = []
    if expired:
        save_index(data)
        dm_targets = take_dm_records_for_pets(expired)
        logger.info("ペット保存期限切れ削除: %s 件", len(expired))
    return PurgeResult(removed_pet_ids=expired, dm_targets=dm_targets)


def stats() -> PetStats:
    data = load_index()
    before_m = str(data.get("promote_month") or "")
    before_c = int(data.get("promote_count") or 0)
    _ensure_promote_month(data)
    gacha_n = len(gacha_entries(data))
    waiting_n = len(waiting_entries(data))
    save_n = sum(
        1
        for row in (data.get("entries") or {}).values()
        if isinstance(row, dict) and str(row.get("state") or "") == STATE_SAVE_UNTIL
    )
    used = int(data.get("promote_count") or 0)
    fails = len([d for d in (data.get("dm_fail_log") or []) if isinstance(d, dict)])
    if before_m != str(data.get("promote_month") or "") or before_c != used:
        save_index(data)
    return PetStats(
        gacha=gacha_n,
        waiting=waiting_n,
        save_until=save_n,
        promote_month=str(data.get("promote_month") or month_key()),
        promote_used=used,
        promote_remaining=max(0, int(cfg.FANPOINT_PET_MONTHLY_PROMOTE_MAX) - used),
        dm_fail_count=fails,
    )


def cooldown_remaining(user_id: int) -> float:
    until = _gacha_cooldown_until.get(user_id, 0.0)
    return max(0.0, until - time.monotonic())


def _arm_cooldown(user_id: int) -> None:
    _gacha_cooldown_until[user_id] = time.monotonic() + float(
        cfg.FANPOINT_PET_GACHA_COOLDOWN_SECONDS
    )


def clear_cooldown_for_tests() -> None:
    _gacha_cooldown_until.clear()


def clear_cooldown_for_user(user_id: int) -> None:
    _gacha_cooldown_until.pop(int(user_id), None)
    from fanpoint.gacha_fx import clear_roll_for_user

    clear_roll_for_user("pet", user_id)



def roll_gacha(store: FanpointStore, user_id: int) -> tuple[str, PetEntry | None, int]:
    """戻り値: (status, entry|None, price).

    status: ok / insufficient / empty / complete / cooldown
    """
    left = cooldown_remaining(user_id)
    if left > 0:
        return "cooldown", None, 0
    pool = gacha_entries()
    if not pool:
        _arm_cooldown(user_id)
        return "empty", None, 0
    user = store.user(user_id)
    ensure_pet_fields(user)
    have = owned_ids(user)
    candidates = [p for p in pool if p.id not in have]
    if not candidates:
        _arm_cooldown(user_id)
        return "complete", None, 0
    price = int(cfg.FANPOINT_PET_COST)
    _, total = balance(store, user_id)
    if total < price:
        return "insufficient", None, price
    pick = random.choice(candidates)
    # Pt 減算と所持追加を同じ save にまとめる（途中落ちで Pt だけ減るのを防ぐ）
    if not spend_total(store, user_id, price, save=False):
        return "insufficient", None, price
    user = store.user(user_id)
    ensure_pet_fields(user)
    user["pets_owned"].append({"id": pick.id, "obtained_at": now().isoformat()})
    store.save(flush=True)
    from fanpoint.ranking import notify_change

    notify_change()
    _arm_cooldown(user_id)
    logger.info("ペットガチャ user=%s pet=%s spent=%s", user_id, pick.id, price)
    return "ok", pick, price


def album_page(
    store: FanpointStore,
    user_id: int,
    *,
    page: int = 0,
) -> tuple[PetEntry | None, dict[str, Any] | None, int, int]:
    """1枚用（互換・新しい順）。(entry, owned_row, index, total)。"""
    rows = list(reversed(owned_records(store.user(user_id))))
    total = len(rows)
    if total <= 0:
        return None, None, 0, 0
    idx = max(0, min(page, total - 1))
    row = rows[idx]
    entry = get_entry(row["id"])
    return entry, row, idx, total


def prune_missing_owned(store: FanpointStore, user_id: int) -> int:
    """index に無いペット所持を取り除く。削除件数。"""
    user = store.user(user_id)
    ensure_pet_fields(user)
    kept: list[Any] = []
    removed = 0
    for row in user["pets_owned"]:
        if not isinstance(row, dict):
            removed += 1
            continue
        pid = str(row.get("id") or "").strip()
        if not pid or get_entry(pid) is None:
            removed += 1
            continue
        kept.append(row)
    if removed:
        user["pets_owned"] = kept
        store.save()
        logger.info("ペット幽霊所持を掃除 user=%s removed=%s", user_id, removed)
    return removed


def album_grid(
    store: FanpointStore,
    user_id: int,
    *,
    page: int = 0,
) -> tuple[list[tuple[PetEntry, dict[str, Any]]], int, int, int]:
    """1ページ最大 ALBUM_PAGE_SIZE 件（新しい入手が先頭）。

    戻り値: ([(entry, row), ...], page, page_count, owned_total)
    """
    prune_missing_owned(store, user_id)
    user = store.user(user_id)
    resolved: list[tuple[PetEntry, dict[str, Any]]] = []
    for row in reversed(owned_records(user)):
        entry = get_entry(row["id"])
        if entry is None:
            continue
        resolved.append((entry, row))
    total = len(resolved)
    if total <= 0:
        return [], 0, 0, 0
    size = int(cfg.FANPOINT_PET_ALBUM_PAGE_SIZE)
    page_count = max(1, (total + size - 1) // size)
    page = max(0, min(page, page_count - 1))
    start = page * size
    items = resolved[start : start + size]
    return items, page, page_count, total


def album_item_lines(items: list[tuple[PetEntry, dict[str, Any]]]) -> str:
    """所持ページ用の1行説明（入手日時・保存期限）。"""
    lines: list[str] = []
    for i, (entry, row) in enumerate(items, start=1):
        obtained = format_obtained_ja(str(row.get("obtained_at") or ""))
        bit = f"{i}. {entry.label()}／{obtained}"
        if entry.state == STATE_SAVE_UNTIL and entry.save_until:
            until = format_save_until_ja(entry.save_until)
            if save_until_urgent(entry.save_until):
                bit += f"\n　**⚠ {until}まで（残りわずか）**"
            else:
                bit += f"\n　{until}まで"
        lines.append(bit)
    return "\n".join(lines)


def _thumbs_dir() -> Path:
    d = cfg.FANPOINT_PET_DIR / ".thumbs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def thumbnail_path_for(entry: PetEntry) -> Path:
    return _thumbs_dir() / f"{entry.id}_{cfg.FANPOINT_PET_THUMB_MAX_PX}.jpg"


def ensure_thumbnail(entry: PetEntry) -> Path | None:
    """長辺 FANPOINT_PET_THUMB_MAX_PX の JPEG を用意。失敗時 None。"""
    return write_jpeg_thumbnail(
        entry.path,
        thumbnail_path_for(entry),
        max_px=int(cfg.FANPOINT_PET_THUMB_MAX_PX),
        quality=int(cfg.FANPOINT_PET_THUMB_JPEG_QUALITY),
        entry_id=entry.id,
        kind_label="ペット",
    )


def _framed_dir() -> Path:
    d = cfg.FANPOINT_PET_DIR / ".framed"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _clear_framed_for(pet_id: str) -> None:
    d = cfg.FANPOINT_PET_DIR / ".framed"
    if not d.is_dir():
        return
    for p in d.glob(f"{pet_id}_*.png"):
        try:
            p.unlink()
        except OSError:
            pass


def _framed_cache_name(entry: PetEntry) -> str:
    try:
        st = entry.path.stat()
        mtime = int(st.st_mtime)
        size = int(st.st_size)
    except OSError:
        mtime, size = 0, 0
    digest = hashlib.md5(
        f"{mtime}:{size}:{entry.label()}".encode("utf-8"),
        usedforsecurity=False,
    ).hexdigest()[:12]
    return f"{entry.id}_{digest}.png"


def ensure_framed_card(entry: PetEntry) -> Path | None:
    """ポラロイド枠付き PNG を用意。合成失敗時は原画像。ファイルなしは None。"""
    if not entry.path.is_file():
        return None
    from fanpoint.gacha_frame import compose_pet_gacha_card

    out = _framed_dir() / _framed_cache_name(entry)
    if out.is_file():
        return out
    data = compose_pet_gacha_card(entry.path, entry.label())
    if not data:
        return entry.path
    _clear_framed_for(entry.id)
    try:
        out.write_bytes(data)
    except OSError:
        logger.warning("ペット枠付きキャッシュ保存に失敗しました id=%s", entry.id, exc_info=True)
        return entry.path
    return out


def album_attachment(entry: PetEntry, *, full: bool = True) -> discord.File | None:
    """所持一覧用。ポラロイド枠付き（合成失敗時は原寸）。"""
    del full  # 互換のため残す（常に枠付き優先）
    path = ensure_framed_card(entry)
    if path is None:
        return None
    filename = (
        f"{entry.id}_polaroid.png"
        if path.parent.name == ".framed"
        else entry.path.name
    )
    return discord.File(path, filename=filename)


def album_attachments(
    items: list[tuple[PetEntry, dict[str, Any]]],
) -> list[discord.File]:
    """1ページ分のポラロイド枠付き（最大 page_size 枚）。"""
    files: list[discord.File] = []
    limit = int(cfg.FANPOINT_PET_ALBUM_PAGE_SIZE)
    for i, (entry, _row) in enumerate(items[:limit], start=1):
        path = ensure_framed_card(entry)
        if path is None:
            continue
        if path.parent.name == ".framed":
            filename = f"{i:02d}_{entry.id}_polaroid.png"
        else:
            filename = f"{i:02d}_{entry.path.name}"
        files.append(discord.File(path, filename=filename))
    return files
