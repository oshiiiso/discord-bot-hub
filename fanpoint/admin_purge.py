"""テスト／開発データのスコープ一括削除。"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Literal

from fanpoint import admin_reset
from fanpoint import arts
from fanpoint import config as cfg
from fanpoint import pets
from fanpoint import seals as seal_mod
from fanpoint import shop_catalog
from fanpoint.gacha_common import empty_index
from fanpoint.storage import FanpointStore
from logging_config import get_logger

logger = get_logger(__name__)

PurgeScope = Literal[
    "users",
    "shop",
    "seals",
    "pets",
    "arts",
    "questions",
    "art_submits",
    "polls",
    "all",
]

# 個別スコープ（`all` 実行時はこの順）
PURGE_PART_SCOPES: tuple[PurgeScope, ...] = (
    "pets",
    "arts",
    "seals",
    "shop",
    "questions",
    "art_submits",
    "polls",
    "users",
)

PURGE_SCOPES: tuple[PurgeScope, ...] = (*PURGE_PART_SCOPES, "all")


def _count_users(store: FanpointStore) -> int:
    users = store.data.get("users") or {}
    n = 0
    for key in users:
        try:
            int(key)
        except (TypeError, ValueError):
            continue
        n += 1
    return n


def _shop_color_shoulder_ids() -> list[str]:
    cat = shop_catalog.get_catalog()
    ids: list[str] = []
    for kind in (shop_catalog.KIND_COLOR, shop_catalog.KIND_SHOULDER):
        for row in cat.items_by_kind(kind):
            sid = str(row.get("id") or "").strip()
            if sid:
                ids.append(sid)
    return ids


def _dir_file_count(path: Path) -> int:
    if not path.is_dir():
        return 0
    n = 0
    for p in path.rglob("*"):
        if p.is_file():
            n += 1
    return n


def preview(store: FanpointStore, scope: PurgeScope) -> dict[str, Any]:
    """削除せず件数サマリ。"""
    scope_s: PurgeScope = scope  # type: ignore[assignment]
    if scope_s == "all":
        return {
            "scope": "all",
            "parts": {s: preview(store, s) for s in PURGE_PART_SCOPES},
        }
    if scope_s == "users":
        return {"scope": scope_s, "users": _count_users(store)}
    if scope_s == "shop":
        ids = _shop_color_shoulder_ids()
        return {"scope": scope_s, "catalog_items": len(ids), "ids": ids[:20]}
    if scope_s == "seals":
        items = seal_mod.list_seals()
        return {"scope": scope_s, "seals": len(items)}
    if scope_s == "pets":
        data = pets.load_index()
        entries = data.get("entries") or {}
        return {
            "scope": scope_s,
            "entries": len(entries) if isinstance(entries, dict) else 0,
            "files": _dir_file_count(cfg.FANPOINT_PET_DIR),
        }
    if scope_s == "arts":
        data = arts.load_index()
        entries = data.get("entries") or {}
        return {
            "scope": scope_s,
            "entries": len(entries) if isinstance(entries, dict) else 0,
            "files": _dir_file_count(cfg.FANPOINT_ART_DIR),
        }
    if scope_s == "questions":
        bag = store.data.get("questions") or {}
        return {"scope": scope_s, "questions": len(bag) if isinstance(bag, dict) else 0}
    if scope_s == "art_submits":
        bag = store.data.get("art_submissions") or {}
        return {
            "scope": scope_s,
            "submissions": len(bag) if isinstance(bag, dict) else 0,
            "files": _dir_file_count(cfg.FANPOINT_ART_SUBMIT_DIR),
        }
    if scope_s == "polls":
        pool = store.data.get("poll_pool") or []
        pool_n = len(pool) if isinstance(pool, list) else 0
        if isinstance(store.data.get("poll_next"), dict):
            pool_n += 1
        active = store.data.get("active_poll")
        return {
            "scope": scope_s,
            "pool": pool_n,
            "active": 1 if isinstance(active, dict) else 0,
        }
    return {"scope": scope_s, "error": "unknown_scope"}


def _wipe_gacha_dir(root: Path) -> int:
    """ディレクトリ内ファイルを削除（ルートは残す）。削除ファイル数。"""
    if not root.is_dir():
        return 0
    n = 0
    for p in sorted(root.rglob("*"), reverse=True):
        try:
            if p.is_file():
                p.unlink()
                n += 1
            elif p.is_dir() and p != root:
                p.rmdir()
        except OSError:
            logger.warning("purge ファイル削除失敗 path=%s", p, exc_info=True)
    return n


def execute(store: FanpointStore, scope: PurgeScope) -> dict[str, Any]:
    """本実行。復旧不可。"""
    if scope == "all":
        parts: dict[str, Any] = {}
        for part in PURGE_PART_SCOPES:
            parts[part] = execute(store, part)
        logger.info("purge all parts=%s", ",".join(PURGE_PART_SCOPES))
        return {"scope": "all", "executed": True, "parts": parts}

    summary = preview(store, scope)
    summary["executed"] = True

    if scope == "users":
        result = admin_reset.reset_all(store, scope="all")
        summary["users_reset"] = int(result.get("users") or 0)
        logger.info("purge users count=%s", summary["users_reset"])
        return summary

    if scope == "shop":
        cat = shop_catalog.get_catalog()
        removed = 0
        for item_id in list(_shop_color_shoulder_ids()):
            if cat.remove(item_id):
                removed += 1
        summary["removed"] = removed
        logger.info("purge shop removed=%s", removed)
        return summary

    if scope == "seals":
        removed = 0
        for item in list(seal_mod.list_seals()):
            ok, _code = seal_mod.delete_seal(store, item.id)
            if ok:
                removed += 1
        summary["removed"] = removed
        logger.info("purge seals removed=%s", removed)
        return summary

    if scope == "pets":
        data = pets.load_index()
        entries = data.get("entries") or {}
        ids = list(entries.keys()) if isinstance(entries, dict) else []
        deleted = 0
        for pid in ids:
            result = pets.delete_pet(store, str(pid), force=True)
            if result.mode == "deleted":
                deleted += 1
        files = _wipe_gacha_dir(cfg.FANPOINT_PET_DIR)
        pets.save_index(empty_index())
        admin_reset.reset_all(store, scope="pets")
        summary["deleted_entries"] = deleted
        summary["files_removed"] = files
        logger.info("purge pets deleted=%s files=%s", deleted, files)
        return summary

    if scope == "arts":
        data = arts.load_index()
        entries = data.get("entries") or {}
        ids = list(entries.keys()) if isinstance(entries, dict) else []
        deleted = 0
        for aid in ids:
            result = arts.delete_art(store, str(aid), force=True)
            if result.mode == "deleted":
                deleted += 1
        files = _wipe_gacha_dir(cfg.FANPOINT_ART_DIR)
        arts.save_index(empty_index())
        admin_reset.reset_all(store, scope="arts")
        summary["deleted_entries"] = deleted
        summary["files_removed"] = files
        logger.info("purge arts deleted=%s files=%s", deleted, files)
        return summary

    if scope == "questions":
        n = len(store.data.get("questions") or {})
        store.data["questions"] = {}
        store.save(flush=True)
        summary["removed"] = n
        logger.info("purge questions removed=%s", n)
        return summary

    if scope == "art_submits":
        bag = store.data.get("art_submissions") or {}
        n = len(bag) if isinstance(bag, dict) else 0
        store.data["art_submissions"] = {}
        store.save(flush=True)
        files = 0
        root = cfg.FANPOINT_ART_SUBMIT_DIR
        if root.is_dir():
            for child in list(root.iterdir()):
                try:
                    if child.is_dir():
                        shutil.rmtree(child)
                        files += 1
                    elif child.is_file():
                        child.unlink()
                        files += 1
                except OSError:
                    logger.warning("purge art_submit 削除失敗 path=%s", child, exc_info=True)
        summary["removed"] = n
        summary["paths_removed"] = files
        logger.info("purge art_submits removed=%s paths=%s", n, files)
        return summary

    if scope == "polls":
        pool = store.data.get("poll_pool") or []
        pool_n = len(pool) if isinstance(pool, list) else 0
        if isinstance(store.data.get("poll_next"), dict):
            pool_n += 1
        active = 1 if isinstance(store.data.get("active_poll"), dict) else 0
        store.data["poll_pool"] = []
        store.data["poll_next"] = None
        store.data["active_poll"] = None
        store.save(flush=True)
        summary["pool_removed"] = pool_n
        summary["active_cleared"] = active
        logger.info("purge polls pool=%s active=%s", pool_n, active)
        return summary

    summary["error"] = "unknown_scope"
    return summary
