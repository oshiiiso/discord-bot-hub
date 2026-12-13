"""ポラロイド枠タイトルの改行・折り返し。"""

from __future__ import annotations

from PIL import Image, ImageDraw

from fanpoint.gacha_frame import (
    _fit_title_text,
    _normalize_title,
    compose_pet_gacha_card,
)


def test_normalize_keeps_newlines() -> None:
    assert _normalize_title("  a\n\n\nb  \n") == "a\n\nb"
    assert _normalize_title("一行") == "一行"


def test_long_and_multiline_fit_in_band() -> None:
    canvas = Image.new("RGBA", (100, 100), (255, 255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    long_one = "あいうえおかきくけこさしすせそたちつてとなにぬねの"
    font, body = _fit_title_text(draw, long_one, max_w=200, max_h=120)
    assert "\n" in body
    bbox = draw.multiline_textbbox((0, 0), body, font=font, spacing=6, stroke_width=1)
    assert bbox[2] - bbox[0] <= 200 + 2
    assert bbox[3] - bbox[1] <= 120 + 2

    multi = "こんにちは\n世界のみなさん"
    _font2, body2 = _fit_title_text(draw, multi, max_w=280, max_h=140)
    assert "こんにちは" in body2 and "世界" in body2


def test_compose_accepts_multiline_title(tmp_path) -> None:
    photo = tmp_path / "p.png"
    Image.new("RGB", (640, 640), (120, 100, 80)).save(photo)
    out = compose_pet_gacha_card(photo, "見つかった・・・！\nまた会えたね")
    assert out is not None and len(out) > 1000


def test_compose_art_with_author(tmp_path) -> None:
    from fanpoint.gacha_frame import compose_art_gacha_card

    photo = tmp_path / "a.png"
    Image.new("RGB", (640, 640), (80, 120, 160)).save(photo)
    with_author = compose_art_gacha_card(photo, "夕焼け", author="作者：テスト")
    anon = compose_art_gacha_card(photo, "#000001", author=None)
    assert with_author is not None and len(with_author) > 1000
    assert anon is not None and len(anon) > 1000
    assert with_author != anon
