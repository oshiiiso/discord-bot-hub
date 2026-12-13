"""自己紹介カードの項目型（games／activity／blurb）。"""

from __future__ import annotations

from fanpoint import profile_card as card
from fanpoint.storage import FanpointStore


def test_ensure_card_migrates_intro_to_blurb(tmp_path) -> None:
    store = FanpointStore(tmp_path / "fp.json")
    user = store.user(1)
    user["profile_card"] = {"created": True, "intro": "旧・長めの自己紹介文です"}
    c = card.ensure_card(user)
    assert c["blurb"] == "旧・長めの自己紹介文です"
    assert c.get("games") == ""
    assert c.get("activity") == ""


def test_render_profile_fields_smoke() -> None:
    png = card.render_profile_card(
        display_name="テスト",
        games="原神・VALORANT",
        activity="平日夜",
        blurb="気軽に誘ってね",
        accent_rgb=(120, 90, 200),
        bg_id=card.BG_NONE,
        frame_id=card.FRAME_NONE,
        shoulder_labels=["囲い隊"],
        seal_ids=[],
        avatar_bytes=None,
    )
    assert png.startswith(b"\x89PNG")
    assert len(png) > 2000


def test_render_survives_long_name_and_max_fields() -> None:
    from fanpoint import profile_card as card

    long_name = "あ" * 40
    max40 = "漢" * 40
    png = card.render_profile_card(
        display_name=long_name,
        games=max40,
        activity=max40,
        blurb=max40,
        accent_rgb=(200, 80, 120),
        bg_id=card.BG_NONE,
        frame_id=card.FRAME_NONE,
        shoulder_labels=["とても長い肩書きチップ名ですよ", "二個目も長めの肩書き", "三"],
        seal_ids=[],
        avatar_bytes=None,
    )
    assert png.startswith(b"\x89PNG")
    assert len(png) > 2000


def test_wrap_and_fit_helpers() -> None:
    from PIL import Image, ImageDraw

    from fanpoint.profile_card import (
        _FONT_UI,
        _fit_chip,
        _fit_font,
        _fit_profile_fields,
        _load_font,
        _seal_centers,
        _wrap_all,
        _wrap_lines,
    )

    canvas = Image.new("RGBA", (200, 100), (255, 255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    font = _load_font(_FONT_UI, 24)
    lines = _wrap_lines(draw, "あいうえおかきくけこさしすせそ", font, 80, max_lines=2)
    assert 1 <= len(lines) <= 2
    assert all(draw.textlength(ln.replace("…", ""), font=font) <= 80 + 40 for ln in lines)
    full = _wrap_all(draw, "あ" * 40, font, 120)
    assert "".join(full) == "あ" * 40
    fitted = _fit_chip(draw, "長いテキストを省略するよ", font, 50)
    assert fitted.endswith("…")
    fnt, text = _fit_font(
        draw, "超長い表示名テスト文字列あああああ", _FONT_UI, max_w=120, size_max=40, size_min=18
    )
    assert draw.textlength(text, font=fnt) <= 120 + 1

    max40 = "漢" * 40
    laid, _lg, _rg = _fit_profile_fields(
        draw,
        [
            ("好きなゲーム", max40, _FONT_UI),
            ("活動時間", max40, _FONT_UI),
            ("ひとこと", max40, _FONT_UI),
        ],
        content_w=520,
        avail_h=280,
    )
    assert len(laid) == 3
    assert all("".join(lines) == max40 for _lab, lines, *_rest in laid)

    centers, sz = _seal_centers(text_x=100, content_w=500, count=5, seal_size=80)
    assert len(centers) == 5
    band_left = 100 + (500 - 500 * 3 / 5) / 2
    band_right = band_left + 500 * 3 / 5
    assert centers[0] - sz / 2 >= band_left - 1
    assert centers[-1] + sz / 2 <= band_right + 1
    assert all(centers[i + 1] - centers[i] >= sz - 0.01 for i in range(4))
    # 狭い帯でも重ねず収める
    c2, sz2 = _seal_centers(text_x=100, content_w=120, count=5, seal_size=80)
    assert all(c2[i + 1] - c2[i] >= sz2 - 0.01 for i in range(4))
    assert c2[0] - sz2 / 2 >= 100 + (120 - 72) / 2 - 1


def test_confirm_and_save_fields(tmp_path) -> None:
    store = FanpointStore(tmp_path / "fp.json")
    ok, code = card.confirm_and_save(
        store,
        7,
        games="原神",
        activity="夜",
        blurb="よろしく",
        bg_id=card.BG_NONE,
        frame_id=card.FRAME_NONE,
        seal_ids=[],
        shoulder_ids=[],
    )
    assert ok and code == "ok"
    c = card.ensure_card(store.user(7))
    assert c["games"] == "原神"
    assert c["activity"] == "夜"
    assert c["blurb"] == "よろしく"
    assert c["intro"] == "よろしく"
