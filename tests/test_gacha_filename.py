from __future__ import annotations

from fanpoint.gacha_filename import build_storage_name, resolve_title_for_add


def test_build_storage_name_without_title() -> None:
    assert build_storage_name("0000000042", ".PNG") == "0000000042.png"


def test_build_storage_name_with_sanitized_title() -> None:
    assert (
        build_storage_name("0000000042", "jpg", '夕焼け / 海:*?"<>|')
        == "0000000042_夕焼け_海.jpg"
    )


def test_resolve_title_for_single_uses_title_only() -> None:
    assert (
        resolve_title_for_add(
            source_filename="元ファイル.png",
            title="指定タイトル",
            title_from_filename=True,
            from_zip=False,
        )
        == "指定タイトル"
    )


def test_resolve_title_for_zip_can_use_filename() -> None:
    assert (
        resolve_title_for_add(
            source_filename="folder/海辺の絵.png",
            title="共通タイトル",
            title_from_filename=True,
            from_zip=True,
        )
        == "海辺の絵"
    )


def test_resolve_title_for_zip_uses_common_title_by_default() -> None:
    assert (
        resolve_title_for_add(
            source_filename="海辺の絵.png",
            title="共通タイトル",
            title_from_filename=False,
            from_zip=True,
        )
        == "共通タイトル"
    )
