"""inbox 取込（ファイル名パース／dry_run／本取込）。"""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image

from fanpoint import arts
from fanpoint import config as cfg
from fanpoint import inbox_import
from fanpoint import pets
from fanpoint import seals as seal_mod
from fanpoint import shop_catalog
from fanpoint.storage import FanpointStore


def _png(path: Path) -> None:
    Image.new("RGB", (16, 16), (200, 80, 80)).save(path, format="PNG")


def test_parse_inbox_name() -> None:
    assert inbox_import.parse_inbox_name(Path("pet_ねこ.png")) == {
        "kind": "pet",
        "title": "ねこ",
    }
    assert inbox_import.parse_inbox_name(Path("art_123456_夕焼け.png")) == {
        "kind": "art",
        "author_id": 123456,
        "title": "夕焼け",
    }
    assert inbox_import.parse_inbox_name(Path("seal_gift_試用_ほし.png")) == {
        "kind": "seal",
        "title": "ほし",
        "category": "試用",
        "gift_only": True,
    }
    assert inbox_import.parse_inbox_name(Path("seal_gift_ほし.png")) is None
    assert inbox_import.parse_inbox_name(Path("seal_shop_桜.png")) == {
        "kind": "seal",
        "title": "桜",
        "category": "",
        "gift_only": False,
    }
    assert inbox_import.parse_inbox_name(Path("seal_shop_季節_桜.png")) == {
        "kind": "seal",
        "title": "桜",
        "category": "季節",
        "gift_only": False,
    }
    assert inbox_import.parse_inbox_name(Path("art_anon_x.png")) is None
    assert inbox_import.parse_inbox_name(Path("readme.txt")) is None


def test_import_inbox_dry_and_execute(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cfg, "FANPOINT_ENABLED", True)
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    pet_dir = tmp_path / "pets"
    art_dir = tmp_path / "arts"
    seal_dir = tmp_path / "seals"
    pet_dir.mkdir()
    art_dir.mkdir()
    seal_dir.mkdir()
    monkeypatch.setattr(cfg, "FANPOINT_INBOX_DIR", inbox)
    monkeypatch.setattr(cfg, "FANPOINT_PET_DIR", pet_dir)
    monkeypatch.setattr(cfg, "FANPOINT_ART_DIR", art_dir)
    monkeypatch.setattr(cfg, "FANPOINT_SEAL_DIR", seal_dir)
    monkeypatch.setattr(cfg, "FANPOINT_PET_POOL_MAX", 100)
    monkeypatch.setattr(cfg, "FANPOINT_ART_POOL_MAX", 100)
    shop_catalog.reset_catalog_for_tests(tmp_path / "shop.json")

    _png(inbox / "pet_みかん.png")
    _png(inbox / "art_42_海.png")
    _png(inbox / "seal_gift_試用_ほし.png")
    _png(inbox / "seal_shop_桜.png")
    _png(inbox / "bad_name.png")

    store = FanpointStore(tmp_path / "fp.json")
    dry = inbox_import.import_inbox(store, dry_run=True, root=inbox)
    assert dry.dry_run is True
    assert len(dry.pets_ok) == 1
    assert len(dry.arts_ok) == 1
    assert len(dry.seals_ok) == 2
    assert any("bad_name" in s for s in dry.skipped)
    assert (inbox / "pet_みかん.png").is_file()

    result = inbox_import.import_inbox(store, dry_run=False, root=inbox)
    assert result.deleted_files >= 4
    assert len(result.pets_ok) == 1
    assert len(result.arts_ok) == 1
    assert len(result.seals_ok) == 2
    assert result.pets_promoted >= 1
    assert result.arts_promoted >= 1
    assert not (inbox / "pet_みかん.png").exists()
    seals = {s.label: s for s in seal_mod.list_seals()}
    assert seals["ほし"].gift_only is True
    assert seals["ほし"].category == "試用"
    assert seals["桜"].gift_only is False
    assert len(pets.gacha_entries()) >= 1
    assert len(arts.gacha_entries()) >= 1
