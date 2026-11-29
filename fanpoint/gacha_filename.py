"""ガチャ画像の保存ファイル名（ペット／絵共通）。"""

from __future__ import annotations

import re
from pathlib import Path

_FORBIDDEN = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_MULTI_US = re.compile(r"_+")
_MAX_NAME_LEN = 180


def sanitize_title_part(title: str | None) -> str:
    """ファイル名に載せるタイトル部分。空なら ''。"""
    raw = (title or "").strip()
    if not raw:
        return ""
    cleaned = _FORBIDDEN.sub("_", raw)
    cleaned = cleaned.replace(" ", "_")
    cleaned = _MULTI_US.sub("_", cleaned).strip("._ ")
    return cleaned


def build_storage_name(entry_id: str, suffix: str, title: str | None = None) -> str:
    """
    タイトルなし → `{ID}{ext}`
    タイトルあり → `{ID}_{safe}{ext}`
    """
    pid = str(entry_id).strip()
    ext = suffix if suffix.startswith(".") else f".{suffix}"
    ext = ext.lower()
    safe = sanitize_title_part(title)
    if not safe:
        name = f"{pid}{ext}"
    else:
        name = f"{pid}_{safe}{ext}"
    if len(name) > _MAX_NAME_LEN:
        # 拡張子と ID_ を残してタイトルを切る
        keep = _MAX_NAME_LEN - len(ext) - len(pid) - 1
        if keep < 1:
            return f"{pid}{ext}"[:_MAX_NAME_LEN]
        name = f"{pid}_{safe[:keep]}{ext}"
    return name


def resolve_title_for_add(
    *,
    source_filename: str,
    title: str | None,
    title_from_filename: bool,
    from_zip: bool,
) -> str | None:
    """add 1枚分のタイトル。SPEC §5.1 どおり。"""
    if from_zip and title_from_filename:
        stem = Path(source_filename or "").stem.strip()
        return stem or None
    cleaned = (title or "").strip() or None
    return cleaned


def rename_storage_file(
    directory: Path,
    old_name: str,
    entry_id: str,
    title: str | None,
) -> str:
    """
    ディスク上のファイルを新規則名へリネーム。成功した新しいファイル名を返す。
    元が無い／同じ名前なら old_name（または計算名）を返す。
    """
    directory.mkdir(parents=True, exist_ok=True)
    old_path = directory / old_name
    suffix = Path(old_name).suffix.lower() or ".png"
    new_name = build_storage_name(entry_id, suffix, title)
    if new_name == old_name:
        return old_name
    new_path = directory / new_name
    if not old_path.is_file():
        return new_name if new_path.is_file() else old_name
    if new_path.exists() and new_path.resolve() != old_path.resolve():
        new_path.unlink()
    old_path.replace(new_path)
    return new_name
