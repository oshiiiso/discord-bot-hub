"""プロフィールカード見た目確認用モック PNG（実装本体ではない）。

自己紹介CH向け: アバター左・表示名・肩書きチップ最大3・自己紹介文・
シール最大5（文の下に横並び）。Pt は載せない。
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "assets" / "profile_card"
WIDTH, HEIGHT = 1200, 630

_FONT_NAME = [
    Path(r"C:\Windows\Fonts\YuGothB.ttc"),
    Path(r"C:\Windows\Fonts\meiryob.ttc"),
    Path(r"C:\Windows\Fonts\NotoSansJP-VF.ttf"),
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
]
_FONT_UI = [
    Path(r"C:\Windows\Fonts\YuGothM.ttc"),
    Path(r"C:\Windows\Fonts\YuGothB.ttc"),
    Path(r"C:\Windows\Fonts\BIZ-UDGothicB.ttc"),
    Path(r"C:\Windows\Fonts\meiryo.ttc"),
    Path(r"C:\Windows\Fonts\NotoSansJP-VF.ttf"),
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
]
_FONT_BIO = [
    Path(r"C:\Windows\Fonts\yumin.ttf"),
    Path(r"C:\Windows\Fonts\yumindb.ttf"),
    Path(r"C:\Windows\Fonts\YuGothR.ttc"),
    Path(r"C:\Windows\Fonts\NotoSerifJP-VF.ttf"),
    Path("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc"),
]


def _load_font(paths: list[Path], size: int) -> ImageFont.ImageFont:
    for path in paths:
        if not path.exists():
            continue
        try:
            return ImageFont.truetype(str(path), size, index=0)
        except OSError:
            continue
    return ImageFont.load_default()


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(int(a[i] * (1 - t) + b[i] * t) for i in range(3))


def _banner(
    size: tuple[int, int],
    c0: tuple[int, int, int],
    c1: tuple[int, int, int],
    c2: tuple[int, int, int] | None = None,
) -> Image.Image:
    w, h = size
    img = Image.new("RGB", size)
    px = img.load()
    mid = c2 or _mix(c0, c1, 0.5)
    for y in range(h):
        for x in range(w):
            t = (x * 0.65 + y * 0.35) / max(w + h * 0.35, 1)
            if t < 0.5:
                c = _mix(c0, mid, t * 2)
            else:
                c = _mix(mid, c1, (t - 0.5) * 2)
            c = _mix(c, (12, 14, 20), (y / max(h - 1, 1)) * 0.22)
            px[x, y] = c
    return img.filter(ImageFilter.GaussianBlur(radius=0.4))


def _avatar_placeholder(size: int, accent: tuple[int, int, int]) -> Image.Image:
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    draw.ellipse((0, 0, size - 1, size - 1), fill=_mix(accent, (40, 42, 50), 0.25) + (255,))
    draw.ellipse((10, 10, size - 11, size - 11), fill=_mix(accent, (70, 72, 85), 0.45) + (255,))
    cx, cy = size // 2, size // 2 - 8
    head_r = int(size * 0.16)
    draw.ellipse(
        (cx - head_r, cy - head_r - 18, cx + head_r, cy + head_r - 18),
        fill=(245, 246, 250, 235),
    )
    body_w, body_h = int(size * 0.34), int(size * 0.28)
    draw.rounded_rectangle(
        (cx - body_w, cy + 18, cx + body_w, cy + 18 + body_h),
        radius=body_w,
        fill=(245, 246, 250, 235),
    )
    return canvas


def _fit_chip_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: float) -> str:
    if draw.textlength(text, font=font) <= max_w:
        return text
    while len(text) > 1 and draw.textlength(text + "…", font=font) > max_w:
        text = text[:-1]
    return text + "…"


def _chip(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    font: ImageFont.ImageFont,
    *,
    fill: tuple[int, int, int, int],
    fg: tuple[int, int, int, int],
    max_text_w: float = 160,
) -> int:
    x, y = xy
    pad_x, pad_y = 16, 8
    fitted = _fit_chip_text(draw, text, font, max_text_w)
    bbox = draw.textbbox((0, 0), fitted, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    w, h = int(tw + pad_x * 2), int(th + pad_y * 2)
    draw.rounded_rectangle((x, y, x + w, y + h), radius=h // 2, fill=fill)
    draw.text((x + pad_x, y + pad_y - 1), fitted, font=font, fill=fg)
    return x + w


def _wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_w: float,
    max_lines: int,
) -> list[str]:
    if not text:
        return []
    lines: list[str] = []
    buf = ""
    for ch in text:
        trial = buf + ch
        if draw.textlength(trial, font=font) <= max_w:
            buf = trial
            continue
        if buf:
            lines.append(buf)
        buf = ch
        if len(lines) >= max_lines:
            break
    if len(lines) < max_lines and buf:
        lines.append(buf)
    consumed = sum(len(x) for x in lines)
    if consumed < len(text) and lines:
        last = lines[-1]
        while len(last) > 1 and draw.textlength(last + "…", font=font) > max_w:
            last = last[:-1]
        lines[-1] = last + "…"
    return lines


def _draw_seal(draw: ImageDraw.ImageDraw, kind: str, cx: int, cy: int, size: int = 88) -> None:
    """意味付きシールの簡易モック（veteran / genshin / fps / cat / dog）。"""
    r_out = size // 2
    # バッジ下地
    fill = {
        "veteran": (90, 70, 40, 230),
        "genshin": (40, 90, 120, 230),
        "fps": (70, 50, 90, 230),
        "cat": (80, 70, 90, 230),
        "dog": (90, 75, 55, 230),
    }.get(kind, (40, 40, 50, 220))
    draw.ellipse((cx - r_out, cy - r_out, cx + r_out, cy + r_out), fill=fill)
    draw.ellipse(
        (cx - r_out + 2, cy - r_out + 2, cx + r_out - 2, cy + r_out - 2),
        outline=(255, 255, 255, 200),
        width=3,
    )
    if kind == "veteran":
        # 王冠っぽいマーク
        draw.polygon(
            [
                (cx - 22, cy + 8),
                (cx - 18, cy - 16),
                (cx - 8, cy - 2),
                (cx, cy - 20),
                (cx + 8, cy - 2),
                (cx + 18, cy - 16),
                (cx + 22, cy + 8),
            ],
            fill=(255, 210, 90, 250),
        )
        draw.rounded_rectangle((cx - 20, cy + 8, cx + 20, cy + 18), radius=3, fill=(255, 210, 90, 250))
    elif kind == "genshin":
        # 元素っぽい菱形
        s = int(size * 0.28)
        draw.polygon([(cx, cy - s), (cx + s, cy), (cx, cy + s), (cx - s, cy)], fill=(120, 220, 255, 250))
        draw.polygon(
            [(cx, cy - s // 2), (cx + s // 2, cy), (cx, cy + s // 2), (cx - s // 2, cy)],
            fill=(255, 255, 255, 200),
        )
    elif kind == "fps":
        # 簡易クロスヘア
        draw.ellipse((cx - 16, cy - 16, cx + 16, cy + 16), outline=(255, 120, 120, 250), width=4)
        draw.line((cx, cy - 22, cx, cy + 22), fill=(255, 200, 200, 250), width=3)
        draw.line((cx - 22, cy, cx + 22, cy), fill=(255, 200, 200, 250), width=3)
    elif kind == "cat":
        # 猫耳＋顔
        draw.polygon([(cx - 22, cy - 4), (cx - 10, cy - 26), (cx - 2, cy - 6)], fill=(255, 220, 180, 250))
        draw.polygon([(cx + 2, cy - 6), (cx + 10, cy - 26), (cx + 22, cy - 4)], fill=(255, 220, 180, 250))
        draw.ellipse((cx - 18, cy - 8, cx + 18, cy + 20), fill=(255, 220, 180, 250))
        draw.ellipse((cx - 8, cy + 2, cx - 2, cy + 8), fill=(40, 30, 30, 250))
        draw.ellipse((cx + 2, cy + 2, cx + 8, cy + 8), fill=(40, 30, 30, 250))
    elif kind == "dog":
        # 犬っぽい顔
        draw.ellipse((cx - 18, cy - 10, cx + 18, cy + 18), fill=(230, 190, 140, 250))
        draw.ellipse((cx - 28, cy - 18, cx - 10, cy + 2), fill=(210, 160, 110, 250))
        draw.ellipse((cx + 10, cy - 18, cx + 28, cy + 2), fill=(210, 160, 110, 250))
        draw.ellipse((cx - 8, cy + 2, cx - 2, cy + 8), fill=(40, 30, 30, 250))
        draw.ellipse((cx + 2, cy + 2, cx + 8, cy + 8), fill=(40, 30, 30, 250))
        draw.ellipse((cx - 5, cy + 10, cx + 5, cy + 16), fill=(80, 50, 40, 250))


def _draw_frame(draw: ImageDraw.ImageDraw, kind: str, accent: tuple[int, int, int]) -> None:
    if kind == "none":
        return
    if kind == "simple":
        draw.rounded_rectangle(
            (6, 6, WIDTH - 7, HEIGHT - 7),
            radius=30,
            outline=_mix(accent, (255, 255, 255), 0.55) + (230,),
            width=5,
        )
        return
    if kind == "ornate":
        draw.rounded_rectangle(
            (5, 5, WIDTH - 6, HEIGHT - 6),
            radius=32,
            outline=_mix(accent, (255, 220, 160), 0.4) + (255,),
            width=9,
        )
        draw.rounded_rectangle(
            (16, 16, WIDTH - 17, HEIGHT - 17),
            radius=26,
            outline=(255, 255, 255, 100),
            width=2,
        )
        for ox, oy in ((26, 26), (WIDTH - 26, 26), (26, HEIGHT - 26), (WIDTH - 26, HEIGHT - 26)):
            draw.ellipse(
                (ox - 9, oy - 9, ox + 9, oy + 9),
                fill=_mix(accent, (255, 230, 180), 0.55) + (240,),
            )


def render_mock(
    *,
    filename: str,
    bg: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int] | None],
    accent: tuple[int, int, int],
    frame: str,
    seals: list[str],
    shoulders: list[str],
    intro: str,
    light: bool = False,
) -> Path:
    c0, c1, c2 = bg
    base = _banner((WIDTH, HEIGHT), c0, c1, c2).convert("RGBA")

    glass = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glass)
    if light:
        gdraw.rounded_rectangle((28, 28, WIDTH - 29, HEIGHT - 29), radius=28, fill=(255, 255, 255, 55))
        gdraw.rounded_rectangle((28, 28, 44, HEIGHT - 29), radius=8, fill=accent + (180,))
        name_fill = accent + (255,)
        bio_fill = (55, 50, 60, 235)
        chip_fill = (accent[0], accent[1], accent[2], 230)
        chip_fg = (255, 255, 255, 255)
        ring = _mix(accent, (255, 255, 255), 0.35)
    else:
        gdraw.rounded_rectangle((28, 28, WIDTH - 29, HEIGHT - 29), radius=28, fill=(10, 12, 18, 120))
        gdraw.rounded_rectangle((28, 28, 44, HEIGHT - 29), radius=8, fill=accent + (200,))
        name_fill = (255, 255, 255, 255)
        bio_fill = (220, 225, 235, 235)
        chip_fill = (accent[0], accent[1], accent[2], 200)
        chip_fg = (255, 255, 255, 255)
        ring = _mix(accent, (255, 255, 255), 0.45)

    image = Image.alpha_composite(base, glass)
    draw = ImageDraw.Draw(image)

    avatar_size = 300
    ax, ay = 70, (HEIGHT - avatar_size) // 2
    shadow = Image.new("RGBA", (avatar_size + 24, avatar_size + 24), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse((8, 12, avatar_size + 15, avatar_size + 19), fill=(0, 0, 0, 90))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=8))
    image.alpha_composite(shadow, (ax - 12, ay - 8))
    avatar = _avatar_placeholder(avatar_size, accent)
    image.alpha_composite(avatar, (ax, ay))
    draw.ellipse(
        (ax - 5, ay - 5, ax + avatar_size + 4, ay + avatar_size + 4),
        outline=ring + (255,),
        width=6,
    )

    text_x = ax + avatar_size + 48
    content_right = WIDTH - 56
    content_w = content_right - text_x

    font_name = _load_font(_FONT_NAME, 56)
    font_chip = _load_font(_FONT_UI, 22)
    font_bio = _load_font(_FONT_BIO, 28)

    draw.text((text_x, 88), "おしーそファン", font=font_name, fill=name_fill)

    chip_y = 158
    chip_x = text_x
    for title in shoulders[:3]:
        chip_x = _chip(
            draw,
            (chip_x, chip_y),
            title,
            font_chip,
            fill=chip_fill,
            fg=chip_fg,
            max_text_w=150,
        )
        chip_x += 12

    # 自己紹介文（下に大きめシール帯を残す）
    seal_size = 88
    gap = 16
    seal_band_y = HEIGHT - 36 - seal_size
    intro_y = 222
    line_h = 36
    max_intro_h = seal_band_y - intro_y - 20
    max_lines = max(1, min(6, max_intro_h // line_h))
    intro_lines = _wrap_text(draw, intro, font_bio, content_w - 8, max_lines=max_lines)
    for i, line in enumerate(intro_lines):
        draw.text((text_x, intro_y + i * line_h), line, font=font_bio, fill=bio_fill)

    # シール最大5・自己紹介文の下に横並び
    chosen = seals[:5]
    if chosen:
        total_w = len(chosen) * seal_size + (len(chosen) - 1) * gap
        sx = text_x
        cy = seal_band_y + seal_size // 2
        if sx + total_w > content_right:
            sx = max(text_x, content_right - total_w)
        for i, kind in enumerate(chosen):
            cx = sx + seal_size // 2 + i * (seal_size + gap)
            _draw_seal(draw, kind, cx, cy, size=seal_size)

    _draw_frame(draw, frame, accent)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / filename
    image.convert("RGB").save(path, format="PNG")
    return path


# 120字以内の自己紹介例
_INTRO = (
    "はじめまして！配信みながらみんなとわいわいするのが好きです。"
    "原神とたまーにFPSもやります。推し活がんばりつつ、"
    "夜ふかし勢なので遅い時間帯によくいます。仲良くしてね！"
)
_SHOULDERS = ["夜ふかし隊", "原神勢", "推し活"]
_SEALS_FEW = ["veteran", "cat"]
_SEALS_FULL = ["veteran", "genshin", "fps", "cat", "dog"]


def main() -> None:
    assert len(_INTRO) <= 120, len(_INTRO)
    paths = [
        render_mock(
            filename="mock_pastel_simple.png",
            bg=((255, 190, 220), (170, 235, 225), (230, 210, 255)),
            accent=(214, 90, 140),
            frame="simple",
            seals=_SEALS_FEW,
            shoulders=_SHOULDERS,
            intro=_INTRO,
            light=True,
        ),
        render_mock(
            filename="mock_night_ornate_star.png",
            bg=((18, 28, 58), (12, 16, 32), (40, 60, 110)),
            accent=(120, 180, 255),
            frame="ornate",
            seals=_SEALS_FULL,
            shoulders=_SHOULDERS,
            intro=_INTRO,
        ),
        render_mock(
            filename="mock_pop_heart.png",
            bg=((90, 40, 140), (255, 110, 80), (180, 50, 120)),
            accent=(255, 220, 80),
            frame="simple",
            seals=["genshin", "cat", "veteran"],
            shoulders=_SHOULDERS,
            intro=_INTRO,
        ),
    ]
    for p in paths:
        print(p)


if __name__ == "__main__":
    main()
