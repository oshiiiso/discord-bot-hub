"""作品ガチャの公開匿名。"""

from __future__ import annotations

from pathlib import Path

from fanpoint import arts
from fanpoint import config as cfg
from fanpoint import messages as msg
from fanpoint.shop_panel import format_art_album_details


def test_add_waiting_anonymous_flag(tmp_path: Path, monkeypatch) -> None:
    art_dir = tmp_path / "arts"
    art_dir.mkdir()
    monkeypatch.setattr(cfg, "FANPOINT_ART_DIR", art_dir)
    monkeypatch.setattr(cfg, "FANPOINT_ART_MAX_BYTES", 10_000_000)
    raw = b"\x89PNG\r\n\x1a\n" + b"0" * 32
    entry = arts.add_waiting_bytes(
        raw,
        filename="a.png",
        author_id=42,
        title="夕焼け",
        anonymous=True,
    )
    assert entry is not None
    assert arts.is_anonymous(entry)
    assert arts.frame_author_caption(entry, display_name="secret") == "作者：匿名"
    loaded = arts.get_entry(entry.id)
    assert loaded is not None and arts.is_anonymous(loaded)


async def _fake_author(_guild, _author_id: int) -> str:
    return "実名さん"


def test_album_hides_author_when_anonymous(tmp_path: Path, monkeypatch) -> None:
    import asyncio

    art_dir = tmp_path / "arts2"
    art_dir.mkdir()
    monkeypatch.setattr(cfg, "FANPOINT_ART_DIR", art_dir)
    monkeypatch.setattr(cfg, "FANPOINT_ART_MAX_BYTES", 10_000_000)
    raw = b"\x89PNG\r\n\x1a\n" + b"0" * 32
    entry = arts.add_waiting_bytes(
        raw,
        filename="b.png",
        author_id=99,
        title="ねこ",
        anonymous=True,
    )
    text = asyncio.run(
        format_art_album_details(
            [(entry, {"obtained_at": "2026-01-01T00:00:00+09:00"})],
            guild=None,
            author_name=_fake_author,
        )
    )
    assert msg.MSG_ART_AUTHOR_ANON in text
    assert "実名さん" not in text
