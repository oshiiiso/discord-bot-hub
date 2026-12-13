"""ガチャ結果用ポラロイド枠の合成（ペット／作品共通）。"""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw

from fanpoint import config as cfg
from fanpoint.profile_card import (
    _FONT_BIO,
    _FONT_UI,
    _LINUX_NOTO_SERIF_REG,
    _load_font,
)

# 枠 PNG の写真穴・タイトル帯（現行 gacha_frame.png 実測。差し替え時は再計測でも可）
_HOLE = (56, 60, 674, 600)  # left, top, right, bottom（right/bottom は inclusive）
_TITLE_TOP = 610
_TITLE_BOTTOM = 750
_TITLE_PAD_X = 48

_ASSETS = Path(__file__).resolve().parent / "assets" / "fonts"

# ポラロイド下余白向け：同梱の手書き（OFL）→ OS 教科書体／明朝 → UI
_FONT_POLAROID = [
    _ASSETS / "Yomogi-Regular.ttf",
    _ASSETS / "ZenKurenaido-Regular.ttf",
    Path(r"C:\Windows\Fonts\UDDigiKyokashoN-R.ttc"),
    Path(r"C:\Windows\Fonts\UDDigiKyokashoN-B.ttc"),
    Path(r"C:\Windows\Fonts\yumin.ttf"),
    Path(r"C:\Windows\Fonts\yumindb.ttf"),
    Path("/usr/share/fonts/opentype/ipafont-mincho/ipam.ttf"),
    Path("/usr/share/fonts/truetype/fonts-japanese-mincho.ttf"),
    *_LINUX_NOTO_SERIF_REG,
    *_FONT_BIO,
    *_FONT_UI,
]


def _photo_hole(frame: Image.Image) -> tuple[int, int, int, int]:
    """透明領域から写真穴を推定。失敗時は定数。"""
    w, h = frame.size
    px = frame.load()
    opaque = [
        (x, y)
        for y in range(h)
        for x in range(w)
        if px[x, y][3] > 128
    ]
    if not opaque:
        return _HOLE
    l = min(x for x, _ in opaque)
    t = min(y for _, y in opaque)
    r = max(x for x, _ in opaque)
    b = max(y for _, y in opaque)
    cy = (t + b) // 2
    runs: list[tuple[int, int]] = []
    x = l
    while x <= r:
        if px[x, cy][3] < 32:
            x0 = x
            while x <= r and px[x, cy][3] < 32:
                x += 1
            runs.append((x0, x - 1))
        else:
            x += 1
    if not runs:
        return _HOLE
    x0, x1 = max(runs, key=lambda z: z[1] - z[0])
    cx = (x0 + x1) // 2
    y = t
    while y <= b and px[cx, y][3] >= 32:
        y += 1
    y0 = y
    while y <= b and px[cx, y][3] < 32:
        y += 1
    y1 = y - 1
    if y1 <= y0 or x1 <= x0:
        return _HOLE
    return (x0, y0, x1, y1)


def _fit_cover(src: Image.Image, box_w: int, box_h: int) -> Image.Image:
    sw, sh = src.size
    if sw <= 0 or sh <= 0:
        return Image.new("RGBA", (box_w, box_h), (0, 0, 0, 255))
    scale = max(box_w / sw, box_h / sh)
    nw, nh = max(1, int(sw * scale)), max(1, int(sh * scale))
    resized = src.resize((nw, nh), Image.Resampling.LANCZOS)
    left = max(0, (nw - box_w) // 2)
    top = max(0, (nh - box_h) // 2)
    return resized.crop((left, top, left + box_w, top + box_h))


def _normalize_title(title: str) -> str:
    """末尾空白を落とし、改行は残す（連続改行は1つに）。"""
    lines = [ln.rstrip() for ln in str(title or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    out: list[str] = []
    blank = False
    for ln in lines:
        if not ln.strip():
            if not blank and out:
                out.append("")
                blank = True
            continue
        out.append(ln.strip())
        blank = False
    return "\n".join(out)


def _wrap_line(draw: ImageDraw.ImageDraw, line: str, font, max_w: int) -> list[str]:
    """1行を max_w に収まるよう文字単位で折り返す。"""
    if not line:
        return [""]
    # すでに短い
    bbox = draw.textbbox((0, 0), line, font=font, stroke_width=1)
    if bbox[2] - bbox[0] <= max_w:
        return [line]
    rows: list[str] = []
    buf = ""
    for ch in line:
        trial = buf + ch
        tb = draw.textbbox((0, 0), trial, font=font, stroke_width=1)
        if buf and (tb[2] - tb[0]) > max_w:
            rows.append(buf)
            buf = ch
        else:
            buf = trial
    if buf:
        rows.append(buf)
    return rows or [""]


def _measure(
    draw: ImageDraw.ImageDraw, body: str, font, *, spacing: int = 6
) -> tuple[int, int]:
    bbox = draw.multiline_textbbox(
        (0, 0), body, font=font, spacing=spacing, stroke_width=1
    )
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def _ellipsis_to_fit(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    font,
    *,
    max_w: int,
    max_h: int,
    spacing: int = 6,
) -> str:
    """行を減らしつつ最終行を…で切って帯に収める。"""
    work = list(lines)
    while work:
        body = "\n".join(work)
        tw, th = _measure(draw, body, font, spacing=spacing)
        if tw <= max_w and th <= max_h:
            return body
        last = work[-1]
        cut = last
        while cut:
            trial_last = (cut[:-1] + "…") if len(cut) > 1 else "…"
            trial_lines = work[:-1] + [trial_last]
            trial = "\n".join(trial_lines)
            tw, th = _measure(draw, trial, font, spacing=spacing)
            if tw <= max_w and th <= max_h:
                return trial
            cut = cut[:-1]
        if len(work) == 1:
            return "…"
        work.pop()
    return "…"


def _fit_title_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    *,
    max_w: int,
    max_h: int,
) -> tuple[object, str]:
    """フォント縮小＋折り返し。戻り値 (font, wrapped)。"""
    spacing = 6
    size = 48
    last_font = _load_font(_FONT_POLAROID, 18)
    last_body = text
    while size >= 18:
        font = _load_font(_FONT_POLAROID, size)
        wrapped_lines: list[str] = []
        for raw in text.split("\n"):
            wrapped_lines.extend(_wrap_line(draw, raw, font, max_w))
        body = "\n".join(wrapped_lines)
        tw, th = _measure(draw, body, font, spacing=spacing)
        last_font, last_body = font, body
        if tw <= max_w and th <= max_h:
            return font, body
        size -= 2
    # 最小フォントでも溢れる → 省略
    body = _ellipsis_to_fit(
        draw,
        last_body.split("\n"),
        last_font,
        max_w=max_w,
        max_h=max_h,
        spacing=spacing,
    )
    return last_font, body


def _draw_title(canvas: Image.Image, title: str, hole: tuple[int, int, int, int]) -> None:
    text = _normalize_title(title)
    if not text:
        return
    x0, _, x1, y1 = hole
    left = x0 + _TITLE_PAD_X
    right = x1 - _TITLE_PAD_X
    top = max(y1 + 8, _TITLE_TOP)
    bottom = min(canvas.size[1] - 30, _TITLE_BOTTOM)
    max_w = max(40, right - left)
    max_h = max(20, bottom - top)
    draw = ImageDraw.Draw(canvas)
    font, body = _fit_title_text(draw, text, max_w=max_w, max_h=max_h)
    bbox = draw.multiline_textbbox(
        (0, 0), body, font=font, spacing=6, stroke_width=1
    )
    tx = left + max(0, (max_w - (bbox[2] - bbox[0])) // 2) - bbox[0]
    ty = top + max(0, (max_h - (bbox[3] - bbox[1])) // 2) - bbox[1]
    ink = (45, 36, 30, 255)
    draw.multiline_text(
        (tx, ty),
        body,
        font=font,
        fill=ink,
        spacing=6,
        align="center",
        stroke_width=1,
        stroke_fill=ink,
    )


def _draw_author(canvas: Image.Image, author: str, hole: tuple[int, int, int, int]) -> None:
    """ポラロイド上枠（写真穴の上）左寄せで作者行を描く。"""
    text = " ".join(str(author or "").split())
    if not text:
        return
    x0, y0, x1, _ = hole
    left = x0
    right = x1
    top = 8
    bottom = max(top + 12, y0 - 6)
    max_w = max(40, right - left)
    max_h = max(12, bottom - top)
    draw = ImageDraw.Draw(canvas)
    font, body = _fit_title_text(draw, text, max_w=max_w, max_h=max_h)
    bbox = draw.textbbox((0, 0), body, font=font, stroke_width=1)
    tx = left - bbox[0]
    ty = top + max(0, (max_h - (bbox[3] - bbox[1])) // 2) - bbox[1]
    ink = (45, 36, 30, 255)
    draw.text(
        (tx, ty),
        body,
        font=font,
        fill=ink,
        stroke_width=1,
        stroke_fill=ink,
    )


def compose_gacha_card(
    photo_path: Path,
    title: str,
    *,
    author: str | None = None,
    frame_path: Path | None = None,
) -> bytes | None:
    """枠＋写真＋下帯タイトル（任意で上枠作者）を合成。枠が無い／読めないときは None。"""
    path = frame_path or cfg.FANPOINT_GACHA_FRAME_PATH
    if not path.is_file():
        return None
    try:
        frame = Image.open(path).convert("RGBA")
        photo = Image.open(photo_path).convert("RGBA")
    except OSError:
        return None
    hole = _photo_hole(frame)
    x0, y0, x1, y1 = hole
    bw, bh = x1 - x0 + 1, y1 - y0 + 1
    fitted = _fit_cover(photo, bw, bh)
    canvas = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    canvas.paste(fitted, (x0, y0))
    canvas = Image.alpha_composite(canvas, frame)
    if author:
        _draw_author(canvas, author, hole)
    _draw_title(canvas, title, hole)
    buf = io.BytesIO()
    canvas.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def compose_pet_gacha_card(photo_path: Path, title: str) -> bytes | None:
    """ペット用（下帯タイトルのみ）。"""
    return compose_gacha_card(photo_path, title)


def compose_art_gacha_card(
    photo_path: Path,
    title: str,
    *,
    author: str | None = None,
) -> bytes | None:
    """作品用（下帯タイトル＋非匿名時は上枠に作者）。"""
    return compose_gacha_card(photo_path, title, author=author)
