"""一時フォルダ（inbox）からのペット／作品／シール一括取込。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fanpoint import arts
from fanpoint import config as cfg
from fanpoint import pets
from fanpoint import seals as seal_mod
from fanpoint.gacha_common import IMAGE_EXTS, is_image_path
from fanpoint.storage import FanpointStore
from logging_config import get_logger

logger = get_logger(__name__)

_PET_RE = re.compile(r"^pet_(.+)$", re.IGNORECASE)
_ART_RE = re.compile(r"^art_(\d+)_(.+)$", re.IGNORECASE)
# seal_gift_<カテゴリ>_<表示名> ／ seal_shop_<表示名> または seal_shop_<カテゴリ>_<表示名>
_SEAL_GIFT_RE = re.compile(r"^seal_gift_(.+)$", re.IGNORECASE)
_SEAL_SHOP_RE = re.compile(r"^seal_shop_(.+)$", re.IGNORECASE)


def _split_category_title(rest: str) -> tuple[str, str]:
    """先頭の _ までをカテゴリ、以降を表示名。_ が無ければカテゴリ空・全体が表示名。"""
    rest = (rest or "").strip()
    if not rest:
        return "", ""
    if "_" not in rest:
        return "", rest
    category, title = rest.split("_", 1)
    return category.strip(), title.strip()


@dataclass
class InboxImportResult:
    pets_ok: list[str] = field(default_factory=list)
    arts_ok: list[str] = field(default_factory=list)
    seals_ok: list[str] = field(default_factory=list)
    pets_promoted: int = 0
    arts_promoted: int = 0
    skipped: list[str] = field(default_factory=list)
    deleted_files: int = 0
    removed_dir: bool = False
    dry_run: bool = False


def inbox_dir() -> Path:
    return Path(cfg.FANPOINT_INBOX_DIR)


def parse_inbox_name(path: Path) -> dict[str, Any] | None:
    """ファイル名から種別を判定。不正なら None（実在ファイルでなくてよい）。"""
    if path.suffix.lower() not in IMAGE_EXTS:
        return None
    stem = path.stem
    m = _ART_RE.match(stem)
    if m:
        author_id = int(m.group(1))
        title = (m.group(2) or "").strip()
        if author_id <= 0 or not title:
            return None
        return {"kind": "art", "author_id": author_id, "title": title}
    m = _PET_RE.match(stem)
    if m:
        title = (m.group(1) or "").strip()
        if not title:
            return None
        return {"kind": "pet", "title": title}
    m = _SEAL_GIFT_RE.match(stem)
    if m:
        category, title = _split_category_title(m.group(1) or "")
        # gift はカテゴリ必須（例: seal_gift_試用_ほし）
        if not category or not title:
            return None
        return {
            "kind": "seal",
            "title": title,
            "category": category,
            "gift_only": True,
        }
    m = _SEAL_SHOP_RE.match(stem)
    if m:
        category, title = _split_category_title(m.group(1) or "")
        if not title:
            return None
        # seal_shop_桜 → カテゴリ空／ seal_shop_季節_桜 → カテゴリあり
        return {
            "kind": "seal",
            "title": title,
            "category": category,
            "gift_only": False,
        }
    return None


def list_inbox_files(root: Path | None = None) -> list[Path]:
    base = root if root is not None else inbox_dir()
    if not base.is_dir():
        return []
    return sorted(
        (p for p in base.iterdir() if p.is_file() and is_image_path(p)),
        key=lambda p: p.name.lower(),
    )


def import_inbox(
    store: FanpointStore,
    *,
    dry_run: bool = False,
    root: Path | None = None,
    delete_success: bool = True,
) -> InboxImportResult:
    """inbox を取り込む。成功ファイルは削除。空ならディレクトリ削除。

    ペット／作品は待機へ入れてから、ガチャ枠の空きぶんだけ promote（超過は待機のまま）。
    """
    result = InboxImportResult(dry_run=dry_run)
    base = root if root is not None else inbox_dir()
    files = list_inbox_files(base)
    if not files:
        if not dry_run and base.is_dir() and not any(base.iterdir()):
            try:
                base.rmdir()
                result.removed_dir = True
            except OSError:
                pass
        return result

    pet_paths: list[tuple[Path, str]] = []
    art_paths: list[tuple[Path, int, str]] = []
    seal_paths: list[tuple[Path, str, str, bool]] = []

    for path in files:
        parsed = parse_inbox_name(path)
        if parsed is None:
            result.skipped.append(f"{path.name}:名前不正")
            continue
        kind = parsed["kind"]
        if kind == "pet":
            pet_paths.append((path, str(parsed["title"])))
        elif kind == "art":
            art_paths.append((path, int(parsed["author_id"]), str(parsed["title"])))
        else:
            seal_paths.append(
                (
                    path,
                    str(parsed["title"]),
                    str(parsed.get("category") or ""),
                    bool(parsed.get("gift_only")),
                )
            )

    if dry_run:
        result.pets_ok = [p.name for p, _ in pet_paths]
        result.arts_ok = [p.name for p, _, _ in art_paths]
        result.seals_ok = [p.name for p, _, _, _ in seal_paths]
        return result

    success_paths: list[Path] = []

    for path, title in pet_paths:
        try:
            raw = path.read_bytes()
            pets.add_waiting_bytes(raw, filename=path.name, title=title)
            result.pets_ok.append(path.name)
            success_paths.append(path)
        except Exception as exc:
            logger.warning("inbox ペット取込失敗 file=%s err=%s", path.name, exc)
            result.skipped.append(f"{path.name}:{exc}")

    for path, author_id, title in art_paths:
        try:
            raw = path.read_bytes()
            arts.add_waiting_bytes(
                raw,
                filename=path.name,
                author_id=author_id,
                title=title,
            )
            result.arts_ok.append(path.name)
            success_paths.append(path)
        except Exception as exc:
            logger.warning("inbox 作品取込失敗 file=%s err=%s", path.name, exc)
            result.skipped.append(f"{path.name}:{exc}")

    for path, title, category, gift_only in seal_paths:
        try:
            raw = path.read_bytes()
            seal_mod.add_seal_bytes(
                raw,
                filename=path.name,
                label=title,
                category=category,
                gift_only=gift_only,
            )
            result.seals_ok.append(path.name)
            success_paths.append(path)
        except Exception as exc:
            logger.warning("inbox シール取込失敗 file=%s err=%s", path.name, exc)
            result.skipped.append(f"{path.name}:{exc}")

    # ガチャ空き枠だけ promote（プール全消し後なら最大 POOL_MAX）
    pet_slots = max(0, int(cfg.FANPOINT_PET_POOL_MAX) - len(pets.gacha_entries()))
    if pet_slots > 0 and result.pets_ok:
        pr = pets.promote_from_waiting(
            store, count=pet_slots, consume_quota=False
        )
        result.pets_promoted = len(pr.promoted_ids)

    art_slots = max(0, int(cfg.FANPOINT_ART_POOL_MAX) - len(arts.gacha_entries()))
    if art_slots > 0 and result.arts_ok:
        ar = arts.promote_from_waiting(
            store, count=art_slots, consume_quota=False
        )
        result.arts_promoted = len(ar.promoted_ids)

    if delete_success:
        for path in success_paths:
            try:
                path.unlink(missing_ok=True)
                result.deleted_files += 1
            except OSError:
                logger.warning("inbox 成功ファイル削除失敗 path=%s", path, exc_info=True)

    if base.is_dir():
        try:
            leftover = list(base.iterdir())
            if not leftover:
                base.rmdir()
                result.removed_dir = True
            # サブディレクトリだけ残っている場合は触らない
        except OSError:
            pass

    logger.info(
        "inbox 取込 pets=%s arts=%s seals=%s skipped=%s promoted_p=%s promoted_a=%s",
        len(result.pets_ok),
        len(result.arts_ok),
        len(result.seals_ok),
        len(result.skipped),
        result.pets_promoted,
        result.arts_promoted,
    )
    return result
