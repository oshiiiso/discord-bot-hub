"""運営向け: 添付1つ（画像1枚 or zip）から画像バイト列を取り出す。"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

IMAGE_EXTS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".gif"})
_CONTENT_TYPE_EXT = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}


def suffix_for(*, filename: str, content_type: str | None = None) -> str:
    suffix = Path(filename or "").suffix.lower()
    if suffix in IMAGE_EXTS:
        return suffix
    ctype = (content_type or "").split(";")[0].strip().lower()
    return _CONTENT_TYPE_EXT.get(ctype, "")


def is_zip(*, filename: str, content_type: str | None = None, raw: bytes | None = None) -> bool:
    name = (filename or "").lower()
    if name.endswith(".zip"):
        return True
    ctype = (content_type or "").split(";")[0].strip().lower()
    if ctype in {"application/zip", "application/x-zip-compressed"}:
        return True
    if raw and len(raw) >= 4 and raw[:2] == b"PK":
        return True
    return False


def extract_images_from_attachment(
    raw: bytes,
    *,
    filename: str,
    content_type: str | None = None,
    max_files: int = 10,
    max_bytes_each: int = 10_485_760,
) -> tuple[list[tuple[str, bytes]], int]:
    """(成功リスト, スキップ数)。成功要素は (ファイル名, 生バイト)。"""
    if len(raw) > max_bytes_each and not is_zip(filename=filename, content_type=content_type, raw=raw):
        return [], 1

    if is_zip(filename=filename, content_type=content_type, raw=raw):
        return _extract_from_zip(raw, max_files=max_files, max_bytes_each=max_bytes_each)

    suffix = suffix_for(filename=filename, content_type=content_type)
    if suffix not in IMAGE_EXTS:
        return [], 1
    if len(raw) > max_bytes_each:
        return [], 1
    name = Path(filename or f"image{suffix}").name
    return [(name, raw)], 0


def _extract_from_zip(
    raw: bytes,
    *,
    max_files: int,
    max_bytes_each: int,
) -> tuple[list[tuple[str, bytes]], int]:
    out: list[tuple[str, bytes]] = []
    skipped = 0
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            members = [
                info
                for info in zf.infolist()
                if not info.is_dir() and not Path(info.filename).name.startswith(".")
            ]
            members.sort(key=lambda i: i.filename.casefold())
            for info in members:
                name = Path(info.filename).name
                suffix = Path(name).suffix.lower()
                if suffix not in IMAGE_EXTS:
                    skipped += 1
                    continue
                if info.file_size > max_bytes_each:
                    skipped += 1
                    continue
                if len(out) >= max_files:
                    skipped += 1
                    continue
                try:
                    data = zf.read(info)
                except Exception:
                    skipped += 1
                    continue
                if len(data) > max_bytes_each:
                    skipped += 1
                    continue
                out.append((name, data))
    except zipfile.BadZipFile:
        return [], 1
    return out, skipped
