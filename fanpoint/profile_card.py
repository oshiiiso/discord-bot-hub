"""プロフィールカード描画・ユーザー状態。"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from fanpoint import config as cfg
from fanpoint import seals as seal_mod
from fanpoint.points import spend_total
from fanpoint.storage import FanpointStore
from logging_config import get_logger

logger = get_logger(__name__)

WIDTH, HEIGHT = 1200, 630

BG_NONE = "bg_none"
FRAME_NONE = "frame_none"

# Discord Select 上限25。運営追加なし前提でコード内蔵をフルに用意する。
# id -> (label, price, (c0, c1, c2|None), pattern)
# pattern: none / dots / stripes_h / stripes_v / stripes_diag / grid / soft_circles / check / sparkles
BUILTIN_BACKGROUNDS: dict[
    str,
    tuple[
        str,
        int,
        tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int] | None],
        str,
    ],
] = {
    BG_NONE: ("スレート", 0, ((48, 52, 64), (32, 36, 48), (56, 60, 72)), "none"),
    "bg_pastel": ("パステル", 0, ((255, 190, 220), (170, 235, 225), (230, 210, 255)), "soft_circles"),
    "bg_night": ("ナイト", 0, ((18, 28, 58), (12, 16, 32), (40, 60, 110)), "sparkles"),
    "bg_pop": ("ポップ", 0, ((90, 40, 140), (255, 110, 80), (180, 50, 120)), "stripes_diag"),
    "bg_mint": ("ミント", 0, ((180, 240, 220), (140, 210, 200), (210, 250, 235)), "dots"),
    "bg_sunset": ("夕焼け", 0, ((255, 140, 90), (255, 90, 120), (120, 50, 90)), "stripes_h"),
    "bg_ocean": ("オーシャン", 0, ((20, 80, 120), (40, 160, 180), (10, 40, 70)), "stripes_v"),
    "bg_sakura": ("さくら", 0, ((255, 220, 230), (255, 180, 200), (240, 200, 220)), "dots"),
    "bg_gold": ("ゴールド", 0, ((60, 45, 20), (180, 140, 60), (40, 30, 15)), "grid"),
    "bg_violet": ("バイオレット", 0, ((40, 20, 70), (120, 60, 160), (20, 10, 40)), "soft_circles"),
    "bg_lavender": ("ラベンダー", 0, ((210, 190, 240), (160, 150, 220), (230, 210, 250)), "dots"),
    "bg_forest": ("フォレスト", 0, ((20, 50, 30), (40, 100, 60), (15, 35, 25)), "stripes_diag"),
    "bg_rose": ("ローズ", 0, ((120, 30, 50), (200, 80, 110), (60, 20, 35)), "soft_circles"),
    "bg_sky": ("スカイ", 0, ((160, 210, 255), (120, 180, 240), (200, 230, 255)), "stripes_h"),
    "bg_mono": ("モノクロ", 0, ((30, 30, 32), (80, 80, 88), (20, 20, 22)), "grid"),
    "bg_peach": ("ピーチ", 0, ((255, 210, 180), (255, 170, 150), (255, 230, 210)), "soft_circles"),
    "bg_ice": ("アイス", 0, ((200, 230, 240), (160, 200, 230), (230, 245, 250)), "stripes_v"),
    "bg_ember": ("エンバー", 0, ((40, 15, 10), (180, 60, 30), (80, 25, 15)), "sparkles"),
    "bg_grape": ("グレープ", 0, ((70, 30, 90), (140, 70, 160), (40, 20, 55)), "check"),
    "bg_matcha": ("抹茶", 0, ((200, 220, 160), (150, 180, 110), (220, 235, 190)), "dots"),
    "bg_candy": ("キャンディ", 0, ((255, 150, 200), (150, 200, 255), (255, 220, 150)), "stripes_diag"),
    "bg_midnight": ("ミッドナイト", 0, ((8, 10, 28), (30, 40, 80), (5, 6, 16)), "sparkles"),
    "bg_sand": ("サンド", 0, ((230, 210, 170), (200, 170, 120), (240, 225, 190)), "grid"),
    "bg_aurora": ("オーロラ", 0, ((20, 60, 80), (80, 220, 180), (120, 80, 200)), "soft_circles"),
}

# id -> (label, price, style_key)  … Select 上限25
BUILTIN_FRAMES: dict[str, tuple[str, int, str]] = {
    FRAME_NONE: ("なし", 0, "none"),
    "frame_simple": ("シンプル", 0, "simple"),
    "frame_ornate": ("飾り枠", 0, "ornate"),
    "frame_thin": ("細線", 0, "thin"),
    "frame_double": ("二重線", 0, "double"),
    "frame_soft": ("やわらか", 0, "soft"),
    "frame_gold": ("金縁", 0, "gold"),
    "frame_neon": ("ネオン", 0, "neon"),
    "frame_ticket": ("チケット", 0, "ticket"),
    "frame_pixel": ("ドット枠", 0, "pixel"),
    "frame_silver": ("銀縁", 0, "silver"),
    "frame_rose": ("ローズ枠", 0, "rose"),
    "frame_wave": ("ウェーブ", 0, "wave"),
    "frame_bevel": ("ベベル", 0, "bevel"),
    "frame_dash": ("破線", 0, "dash"),
    "frame_bold": ("太枠", 0, "bold"),
    "frame_inset": ("インセット", 0, "inset"),
    "frame_ribbon": ("リボン", 0, "ribbon"),
    "frame_corner": ("コーナー", 0, "corner"),
    "frame_glow": ("グロウ", 0, "glow"),
    "frame_film": ("フィルム", 0, "film"),
    "frame_scallop": ("スカラップ", 0, "scallop"),
    "frame_tech": ("テック", 0, "tech"),
    "frame_wood": ("ウッド", 0, "wood"),
}

def iter_backgrounds() -> list[tuple[str, tuple]]:
    """セレクト用。既定（スレート）先頭、ほかは id 昇順。"""
    rest = sorted(
        ((bid, meta) for bid, meta in BUILTIN_BACKGROUNDS.items() if bid != BG_NONE),
        key=lambda kv: kv[0].casefold(),
    )
    return [(BG_NONE, BUILTIN_BACKGROUNDS[BG_NONE]), *rest]


def iter_frames() -> list[tuple[str, tuple]]:
    """セレクト用。なし先頭、ほかは id 昇順。"""
    rest = sorted(
        ((fid, meta) for fid, meta in BUILTIN_FRAMES.items() if fid != FRAME_NONE),
        key=lambda kv: kv[0].casefold(),
    )
    return [(FRAME_NONE, BUILTIN_FRAMES[FRAME_NONE]), *rest]


# Linux は fonts-noto-cjk 想定（パスはディストリで多少違うので複数候補）
_LINUX_NOTO_SANS_BOLD = [
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
    Path("/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc"),
]
_LINUX_NOTO_SANS_REG = [
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    Path("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc"),
]
_LINUX_NOTO_SERIF_REG = [
    Path("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc"),
    Path("/usr/share/fonts/noto-cjk/NotoSerifCJK-Regular.ttc"),
]

_FONT_NAME = [
    Path(r"C:\Windows\Fonts\YuGothB.ttc"),
    Path(r"C:\Windows\Fonts\meiryob.ttc"),
    Path(r"C:\Windows\Fonts\NotoSansJP-VF.ttf"),
    *_LINUX_NOTO_SANS_BOLD,
]
_FONT_UI = [
    Path(r"C:\Windows\Fonts\YuGothM.ttc"),
    Path(r"C:\Windows\Fonts\YuGothB.ttc"),
    Path(r"C:\Windows\Fonts\meiryo.ttc"),
    Path(r"C:\Windows\Fonts\NotoSansJP-VF.ttf"),
    *_LINUX_NOTO_SANS_REG,
    *_LINUX_NOTO_SANS_BOLD,
]
_FONT_BIO = [
    Path(r"C:\Windows\Fonts\yumin.ttf"),
    Path(r"C:\Windows\Fonts\yumindb.ttf"),
    Path(r"C:\Windows\Fonts\YuGothR.ttc"),
    Path(r"C:\Windows\Fonts\NotoSerifJP-VF.ttf"),
    *_LINUX_NOTO_SERIF_REG,
    *_LINUX_NOTO_SANS_REG,
    *_LINUX_NOTO_SANS_BOLD,
]


def ensure_card(user: dict[str, Any]) -> dict[str, Any]:
    card = user.get("profile_card")
    if not isinstance(card, dict):
        card = {}
        user["profile_card"] = card
    card.setdefault("created", False)
    card.setdefault("games", "")
    card.setdefault("activity", "")
    card.setdefault("blurb", "")
    card.setdefault("bg_id", BG_NONE)
    card.setdefault("frame_id", FRAME_NONE)
    card.setdefault("seal_ids", [])
    card.setdefault("shoulder_ids", [])
    # 旧 intro（長文）→ ひとことへ移行（blurb が空のときだけ）
    legacy = str(card.get("intro") or "").strip()
    if legacy and not str(card.get("blurb") or "").strip():
        card["blurb"] = legacy[: int(cfg.FANPOINT_CARD_BLURB_MAX)]
    seal_mod.ensure_user_seals(user)
    return card


def _clip_field(raw: str | None, max_len: int) -> str:
    return (raw or "").strip()[: max(1, int(max_len))]


def _load_font(paths: list[Path], size: int):
    from PIL import ImageFont

    for path in paths:
        if not path.exists():
            continue
        try:
            return ImageFont.truetype(str(path), size, index=0)
        except OSError:
            continue
    return ImageFont.load_default()


def _luma(rgb: tuple[int, int, int]) -> float:
    """知覚に近い相対輝度（0〜255 スケール）。"""
    r, g, b = rgb
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _bg_is_light(
    c0: tuple[int, int, int],
    c1: tuple[int, int, int],
    c2: tuple[int, int, int] | None,
) -> bool:
    """グラデ全体の明るさで判定（先頭色だけだと中間トーンで外れる）。"""
    stops = [c0, c1] + ([c2] if c2 is not None else [])
    return sum(_luma(c) for c in stops) / len(stops) > 150


def _text_halo(
    draw,
    xy: tuple[float, float],
    text: str,
    *,
    font,
    fill,
    halo: tuple[int, int, int, int],
) -> None:
    """細い縁取りで背景模様との被りを抑える。"""
    x, y = xy
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, -1), (-1, 1), (1, 1)):
        draw.text((x + dx, y + dy), text, font=font, fill=halo)
    draw.text((x, y), text, font=font, fill=fill)


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(int(a[i] * (1 - t) + b[i] * t) for i in range(3))


def _contrast_chip(
    accent: tuple[int, int, int],
) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]]:
    """肩書きチップ: 塗りを十分暗くして白文字（明るい装備色でも潰さない）。"""
    fill = accent
    if _luma(fill) > 120:
        # 明るい色はバッジ用に沈める
        fill = _mix(fill, (32, 30, 40), 0.62)
    if _luma(fill) > 130:
        fill = _mix(fill, (22, 20, 28), 0.55)
    return fill + (245,), (255, 255, 255, 255)


def _banner(c0, c1, c2=None, pattern: str = "none"):
    from PIL import Image, ImageDraw, ImageFilter

    mid = c2 or _mix(c0, c1, 0.5)
    # 横方向グラデを列ごとに塗って高速化
    img = Image.new("RGB", (WIDTH, HEIGHT))
    px = img.load()
    cols: list[tuple[int, int, int]] = []
    for x in range(WIDTH):
        t = x / max(WIDTH - 1, 1)
        if t < 0.5:
            cols.append(_mix(c0, mid, t * 2))
        else:
            cols.append(_mix(mid, c1, (t - 0.5) * 2))
    for y in range(HEIGHT):
        shade = (y / max(HEIGHT - 1, 1)) * 0.22
        for x in range(WIDTH):
            px[x, y] = _mix(cols[x], (12, 14, 20), shade)
    img = img.filter(ImageFilter.GaussianBlur(radius=0.4)).convert("RGBA")
    _apply_pattern(img, pattern, accent=_mix(c0, c1, 0.5))
    return img


def _apply_pattern(img, pattern: str, *, accent: tuple[int, int, int]) -> None:
    from PIL import Image, ImageDraw

    if pattern in {"", "none", None}:
        return
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    ink = accent + (55,)
    ink2 = (255, 255, 255, 40)

    if pattern == "dots":
        for y in range(24, HEIGHT, 36):
            for x in range(24, WIDTH, 36):
                d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=ink2)
    elif pattern == "stripes_h":
        for y in range(0, HEIGHT, 28):
            d.rectangle((0, y, WIDTH, y + 10), fill=ink)
    elif pattern == "stripes_v":
        for x in range(0, WIDTH, 36):
            d.rectangle((x, 0, x + 12, HEIGHT), fill=ink)
    elif pattern == "stripes_diag":
        for i in range(-HEIGHT, WIDTH + HEIGHT, 42):
            d.line([(i, 0), (i + HEIGHT, HEIGHT)], fill=ink, width=10)
    elif pattern == "grid":
        for x in range(0, WIDTH, 48):
            d.line([(x, 0), (x, HEIGHT)], fill=ink2, width=1)
        for y in range(0, HEIGHT, 48):
            d.line([(0, y), (WIDTH, y)], fill=ink2, width=1)
    elif pattern == "soft_circles":
        for i, (cx, cy, r) in enumerate(
            ((180, 140, 160), (980, 420, 200), (700, 80, 120), (400, 500, 150), (1100, 200, 100))
        ):
            col = (ink2 if i % 2 == 0 else ink)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=18)
    elif pattern == "check":
        step = 40
        for y in range(0, HEIGHT, step):
            for x in range(0, WIDTH, step):
                if ((x // step) + (y // step)) % 2 == 0:
                    d.rectangle((x, y, x + step, y + step), fill=(0, 0, 0, 28))
    elif pattern == "sparkles":
        pts = (
            (120, 80), (260, 200), (400, 60), (520, 300), (680, 120),
            (820, 260), (940, 90), (1080, 340), (200, 480), (750, 500),
            (980, 520), (60, 360), (600, 400), (1100, 180),
        )
        for x, y in pts:
            d.line([(x - 6, y), (x + 6, y)], fill=ink2, width=2)
            d.line([(x, y - 6), (x, y + 6)], fill=ink2, width=2)

    img.alpha_composite(overlay)


def _fit_chip(draw, text: str, font, max_w: float) -> str:
    text = str(text or "")
    if max_w <= 8:
        return "…"
    if draw.textlength(text, font=font) <= max_w:
        return text
    while len(text) > 1 and draw.textlength(text + "…", font=font) > max_w:
        text = text[:-1]
    return text + "…"


def _fit_font(
    draw,
    text: str,
    font_paths: list[Path],
    *,
    max_w: float,
    size_max: int,
    size_min: int,
):
    """幅に収まるまでフォントを縮小。収まらなければ最小サイズ＋省略。"""
    raw = str(text or "")
    size = int(size_max)
    font = _load_font(font_paths, size)
    while size > size_min:
        font = _load_font(font_paths, size)
        if draw.textlength(raw, font=font) <= max_w:
            return font, raw
        size -= 2
    font = _load_font(font_paths, size_min)
    return font, _fit_chip(draw, raw, font, max_w)


def _wrap_all(draw, text: str, font, max_w: float) -> list[str]:
    """全文を幅内で折り返す（省略しない）。"""
    raw = " ".join(str(text or "").split())
    if not raw:
        return []
    if max_w <= 8:
        return [raw]
    lines: list[str] = []
    buf = ""
    for ch in raw:
        trial = buf + ch
        if draw.textlength(trial, font=font) <= max_w:
            buf = trial
            continue
        if buf:
            lines.append(buf)
            buf = ch
            # 1文字でも幅超過ならその文字だけで行にする
            if draw.textlength(buf, font=font) > max_w:
                lines.append(buf)
                buf = ""
        else:
            lines.append(ch)
            buf = ""
    if buf:
        lines.append(buf)
    return lines


def _wrap_lines(
    draw,
    text: str,
    font,
    max_w: float,
    *,
    max_lines: int = 2,
) -> list[str]:
    """1行幅に収まるよう折り返し。溢れたら最終行を…。"""
    full = _wrap_all(draw, text, font, max_w)
    if not full or max_lines < 1:
        return []
    if len(full) <= max_lines:
        return full
    kept = full[: max_lines - 1]
    rest = "".join(full[max_lines - 1 :])
    kept.append(_fit_chip(draw, rest, font, max_w))
    return kept


def _block_height(
    draw,
    *,
    label: str,
    lines: list[str],
    font_label,
    font_value,
    line_gap: int,
) -> int:
    lab_bb = draw.textbbox((0, 0), label, font=font_label)
    lab_h = lab_bb[3] - lab_bb[1]
    value_h = 0
    for i, line in enumerate(lines):
        lb = draw.textbbox((0, 0), line, font=font_value)
        value_h += lb[3] - lb[1]
        if i + 1 < len(lines):
            value_h += line_gap
    return int(lab_h + 8 + max(value_h, 1))


def _fit_profile_fields(
    draw,
    fields: list[tuple[str, str, list]],
    *,
    content_w: float,
    avail_h: float,
) -> tuple[list[tuple[str, list[str], object, object, int]], int, int]:
    """項目をエリア内に収める。フォントを下げて全文表示を優先する。

    戻り値: ([(label, lines, font_label, font_value, block_h), ...], line_gap, row_gap)
    """
    empty: tuple[list[tuple[str, list[str], object, object, int]], int, int] = ([], 8, 18)
    if not fields or avail_h <= 24:
        return empty

    size_v, size_l = 36, 26
    # 肩書き3＋シール帯でも40字×3が収まるよう下限を低めに
    size_v_min, size_l_min = 12, 10
    # row_gap 下限: 項目下線＋文字との隙間を行間に描くため（フィット後に広げない）
    line_gap, row_gap = 8, 20
    row_gap_min = 16

    def measure(sv: int, sl: int, lg: int, rg: int):
        laid: list[tuple[str, list[str], object, object, int]] = []
        total = 0
        for lab, val, paths in fields:
            fl = _load_font(_FONT_UI, sl)
            fv = _load_font(paths, sv)
            lines = _wrap_all(draw, val, fv, content_w)
            if not lines:
                continue
            bh = _block_height(
                draw, label=lab, lines=lines, font_label=fl, font_value=fv, line_gap=lg
            )
            if laid:
                total += rg
            total += bh
            laid.append((lab, lines, fl, fv, bh))
        return laid, total

    laid, total = measure(size_v, size_l, line_gap, row_gap)
    while total > avail_h and (size_v > size_v_min or size_l > size_l_min):
        if size_v > size_v_min:
            size_v -= 2
        if size_l > size_l_min and size_l > size_v - 10:
            size_l = max(size_l_min, size_l - 2)
        laid, total = measure(size_v, size_l, line_gap, row_gap)

    while total > avail_h and (line_gap > 2 or row_gap > row_gap_min):
        if line_gap > 2:
            line_gap -= 1
        if row_gap > row_gap_min:
            row_gap -= 2
        laid, total = measure(size_v, size_l, line_gap, row_gap)

    # 最小でも収まらない稀ケースだけ末尾省略（通常の40字×3では到達しない）
    if total > avail_h and laid:
        capped: list[tuple[str, list[str], object, object, int]] = []
        used = 0.0
        for lab, lines, fl, fv, _bh in laid:
            rg = row_gap if capped else 0
            remain = avail_h - used - rg
            if remain < 20:
                break
            keep = list(lines)
            bh = _block_height(
                draw, label=lab, lines=keep, font_label=fl, font_value=fv, line_gap=line_gap
            )
            while bh > remain and len(keep) > 1:
                overflow = keep[-1]
                keep = keep[:-1]
                keep[-1] = _fit_chip(draw, keep[-1] + overflow, fv, content_w)
                bh = _block_height(
                    draw, label=lab, lines=keep, font_label=fl, font_value=fv, line_gap=line_gap
                )
            if bh > remain:
                keep = [_fit_chip(draw, "".join(lines), fv, content_w)]
                bh = _block_height(
                    draw, label=lab, lines=keep, font_label=fl, font_value=fv, line_gap=line_gap
                )
                if bh > remain:
                    break
            used += rg + bh
            capped.append((lab, keep, fl, fv, bh))
        return capped, line_gap, row_gap

    return laid, line_gap, row_gap


def _seal_centers(
    *,
    text_x: float,
    content_w: float,
    count: int,
    seal_size: int,
) -> tuple[list[float], int]:
    """自己紹介エリア幅を5分割し、中央3つ分にシールを均等配置。

    戻り値: (各シール中心x, 実際のシールサイズ)
    """
    if count <= 0:
        return [], seal_size
    band_w = max(1.0, content_w * 3.0 / 5.0)
    band_left = text_x + (content_w - band_w) / 2.0
    gap_min = 8
    if count == 1:
        size = max(1, min(seal_size, int(band_w)))
        return [band_left + band_w / 2.0], size
    # 重ならない最大辺（帯幅と隙間から）。下限で帯をはみ出させない
    max_size = int((band_w - gap_min * (count - 1)) / count)
    size = max(1, min(seal_size, max_size))
    span = band_w - size
    step = span / (count - 1)
    return [band_left + size / 2.0 + i * step for i in range(count)], size


def _avatar_from_bytes(raw: bytes | None, size: int, accent: tuple[int, int, int]):
    from PIL import Image, ImageDraw

    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    if raw:
        try:
            av = Image.open(io.BytesIO(raw)).convert("RGBA")
            av = av.resize((size, size), Image.Resampling.LANCZOS)
            mask = Image.new("L", (size, size), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
            canvas.paste(av, (0, 0), mask)
            return canvas
        except OSError:
            logger.warning("アバター画像の読込に失敗しました", exc_info=True)
    draw = ImageDraw.Draw(canvas)
    draw.ellipse((0, 0, size - 1, size - 1), fill=_mix(accent, (70, 72, 85), 0.4) + (255,))
    return canvas


def render_profile_card(
    *,
    display_name: str,
    games: str = "",
    activity: str = "",
    blurb: str = "",
    intro: str = "",  # 旧互換（blurb 未指定時のフォールバック）
    accent_rgb: tuple[int, int, int] | None,
    bg_id: str,
    frame_id: str,
    shoulder_labels: list[str],
    seal_ids: list[str],
    avatar_bytes: bytes | None = None,
) -> bytes:
    from PIL import Image, ImageDraw, ImageFilter

    from fanpoint import messages as msg

    accent = accent_rgb or (180, 180, 190)
    bg = BUILTIN_BACKGROUNDS.get(bg_id) or BUILTIN_BACKGROUNDS[BG_NONE]
    c0, c1, c2 = bg[2]
    pattern = bg[3] if len(bg) > 3 else "none"
    light = _bg_is_light(c0, c1, c2)
    chip_fill, chip_fg = _contrast_chip(accent)

    base = _banner(c0, c1, c2, pattern=pattern)
    glass = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glass)
    if light:
        # 全体は薄く、文字帯は濃いスクラムで模様を抑える
        gdraw.rounded_rectangle((28, 28, WIDTH - 29, HEIGHT - 29), radius=28, fill=(255, 255, 255, 40))
        gdraw.rounded_rectangle((28, 28, 44, HEIGHT - 29), radius=8, fill=accent + (200,))
        name_fill = (40, 36, 48, 255)
        bio_fill = (45, 42, 52, 245)
        label_fill = (80, 75, 90, 235)
        rule_fill = _mix(accent, (70, 65, 80), 0.45) + (120,)
        halo = (255, 255, 255, 170)
        ring = _mix(accent, (255, 255, 255), 0.35)
        text_panel = (255, 255, 255, 150)
    else:
        gdraw.rounded_rectangle((28, 28, WIDTH - 29, HEIGHT - 29), radius=28, fill=(10, 12, 18, 100))
        gdraw.rounded_rectangle((28, 28, 44, HEIGHT - 29), radius=8, fill=accent + (200,))
        name_fill = (255, 255, 255, 255)
        bio_fill = (235, 238, 245, 245)
        label_fill = (190, 195, 210, 230)
        rule_fill = _mix(accent, (220, 225, 240), 0.55) + (100,)
        halo = (0, 0, 0, 160)
        ring = _mix(accent, (255, 255, 255), 0.45)
        text_panel = (8, 10, 16, 150)

    image = Image.alpha_composite(base, glass)
    draw = ImageDraw.Draw(image)

    avatar_size = 300
    ax, ay = 70, (HEIGHT - avatar_size) // 2
    shadow = Image.new("RGBA", (avatar_size + 24, avatar_size + 24), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse((8, 12, avatar_size + 15, avatar_size + 19), fill=(0, 0, 0, 90))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=8))
    image.alpha_composite(shadow, (ax - 12, ay - 8))
    image.alpha_composite(_avatar_from_bytes(avatar_bytes, avatar_size, accent), (ax, ay))
    draw.ellipse((ax - 5, ay - 5, ax + avatar_size + 4, ay + avatar_size + 4), outline=ring + (255,), width=6)

    text_x = ax + avatar_size + 48
    content_right = WIDTH - 56
    content_w = max(120, content_right - text_x)
    # 文字カラム背面のパネル（グラデ／模様との被り対策）
    panel = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    ImageDraw.Draw(panel).rounded_rectangle(
        (text_x - 28, 40, WIDTH - 40, HEIGHT - 40),
        radius=24,
        fill=text_panel,
    )
    image.alpha_composite(panel)
    draw = ImageDraw.Draw(image)

    font_chip = _load_font(_FONT_UI, 24)

    display = (display_name or "メンバー").strip() or "メンバー"
    font_name, name = _fit_font(
        draw, display, _FONT_NAME, max_w=content_w, size_max=58, size_min=32
    )
    name_bbox = draw.textbbox((0, 0), name, font=font_name)
    name_h = name_bbox[3] - name_bbox[1]
    name_y = 64
    _text_halo(draw, (text_x, name_y), name, font=font_name, fill=name_fill, halo=halo)

    chip_y = name_y + name_h + 20
    chip_h = 0
    chip_x = text_x
    for title in shoulder_labels[: cfg.FANPOINT_CARD_SHOULDER_MAX]:
        left = content_right - chip_x
        if left < 56:
            break
        fitted = _fit_chip(draw, title, font_chip, max(24, left - 36))
        bbox = draw.textbbox((0, 0), fitted, font=font_chip)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        w, h = int(tw + 32), int(th + 16)
        if chip_x + w > content_right:
            break
        draw.rounded_rectangle(
            (chip_x, chip_y, chip_x + w, chip_y + h),
            radius=h // 2,
            fill=chip_fill,
        )
        draw.text((chip_x + 16, chip_y + 7), fitted, font=font_chip, fill=chip_fg)
        chip_x += w + 12
        chip_h = max(chip_h, h)

    seals = [s for s in seal_ids[: cfg.FANPOINT_CARD_SEAL_MAX] if s]
    # カード上の表示サイズ（素材は FANPOINT_SEAL_SIZE_PX。ここはレイアウト用）
    seal_size_pref = 112  # 旧80の約1.4倍（1.3〜1.5倍のあいだ）
    # シール有無で項目エリア下端を変える（無い分は文字に使う）
    seal_band_y = (HEIGHT - 32 - seal_size_pref) if seals else (HEIGHT - 40)
    fields_top = chip_y + (chip_h + 28 if chip_h else 16)
    # 末尾項目の下線＋文字隙間分を確保
    avail_h = max(40.0, float(seal_band_y - 24 - fields_top))

    games_s = _clip_field(games, cfg.FANPOINT_CARD_GAMES_MAX)
    activity_s = _clip_field(activity, cfg.FANPOINT_CARD_ACTIVITY_MAX)
    blurb_s = _clip_field(blurb or intro, cfg.FANPOINT_CARD_BLURB_MAX)
    field_specs: list[tuple[str, str, list]] = []
    if games_s:
        field_specs.append((msg.MSG_CARD_LABEL_GAMES, games_s, _FONT_UI))
    if activity_s:
        field_specs.append((msg.MSG_CARD_LABEL_ACTIVITY, activity_s, _FONT_UI))
    if blurb_s:
        field_specs.append((msg.MSG_CARD_LABEL_BLURB, blurb_s, _FONT_BIO))

    laid, line_gap, row_gap = _fit_profile_fields(
        draw, field_specs, content_w=content_w, avail_h=avail_h
    )
    row_y = fields_top
    for i, (lab, lines, fl, fv, block_h) in enumerate(laid):
        if i:
            row_y += row_gap
        lab_bb = draw.textbbox((0, 0), lab, font=fl)
        lab_h = lab_bb[3] - lab_bb[1]
        _text_halo(draw, (text_x, row_y), lab, font=fl, fill=label_fill, halo=halo)
        vy = row_y + lab_h + 8
        for line in lines:
            _text_halo(draw, (text_x, vy), line, font=fv, fill=bio_fill, halo=halo)
            lb = draw.textbbox((0, 0), line, font=fv)
            vy += lb[3] - lb[1] + line_gap
        row_y += block_h
        # 項目ごとの下線（文字との隙間を空ける）
        uy = int(row_y + 12)
        draw.line((text_x, uy, text_x + content_w, uy), fill=rule_fill, width=2)
        # アクセントの細いマーク（左端）
        mark = accent + (200,)
        draw.line((text_x, uy, text_x + 36, uy), fill=mark, width=3)

    if seals:
        centers, seal_size = _seal_centers(
            text_x=text_x,
            content_w=content_w,
            count=len(seals),
            seal_size=seal_size_pref,
        )
        cy = HEIGHT - 32 - seal_size // 2
        for sid, cx in zip(seals, centers, strict=False):
            seal_im = seal_mod.load_seal_image(sid)
            if seal_im is None:
                continue
            seal_im = seal_im.resize((seal_size, seal_size), Image.Resampling.LANCZOS)
            image.alpha_composite(
                seal_im, (int(cx - seal_size / 2), int(cy - seal_size / 2))
            )

    fid = frame_id if frame_id in BUILTIN_FRAMES else FRAME_NONE
    _draw_frame(draw, BUILTIN_FRAMES[fid][2], accent)

    buf = io.BytesIO()
    image.convert("RGBA").save(buf, format="PNG")
    return buf.getvalue()


def _draw_frame(draw, style: str, accent: tuple[int, int, int]) -> None:
    if style == "none":
        return
    if style == "simple":
        draw.rounded_rectangle(
            (6, 6, WIDTH - 7, HEIGHT - 7),
            radius=30,
            outline=_mix(accent, (255, 255, 255), 0.55) + (230,),
            width=5,
        )
        return
    if style == "ornate":
        draw.rounded_rectangle(
            (5, 5, WIDTH - 6, HEIGHT - 6),
            radius=32,
            outline=_mix(accent, (255, 220, 160), 0.4) + (255,),
            width=9,
        )
        draw.rounded_rectangle((16, 16, WIDTH - 17, HEIGHT - 17), radius=26, outline=(255, 255, 255, 100), width=2)
        for ox, oy in ((26, 26), (WIDTH - 26, 26), (26, HEIGHT - 26), (WIDTH - 26, HEIGHT - 26)):
            draw.ellipse((ox - 8, oy - 8, ox + 8, oy + 8), fill=_mix(accent, (255, 230, 180), 0.5) + (230,))
        return
    if style == "thin":
        draw.rounded_rectangle(
            (10, 10, WIDTH - 11, HEIGHT - 11),
            radius=22,
            outline=(255, 255, 255, 160),
            width=2,
        )
        return
    if style == "double":
        col = _mix(accent, (255, 255, 255), 0.35) + (220,)
        draw.rounded_rectangle((8, 8, WIDTH - 9, HEIGHT - 9), radius=28, outline=col, width=3)
        draw.rounded_rectangle((18, 18, WIDTH - 19, HEIGHT - 19), radius=22, outline=col, width=2)
        return
    if style == "soft":
        draw.rounded_rectangle(
            (4, 4, WIDTH - 5, HEIGHT - 5),
            radius=36,
            outline=_mix(accent, (255, 220, 230), 0.5) + (140,),
            width=12,
        )
        return
    if style == "gold":
        gold = (220, 180, 80, 255)
        draw.rounded_rectangle((6, 6, WIDTH - 7, HEIGHT - 7), radius=28, outline=gold, width=7)
        draw.rounded_rectangle((16, 16, WIDTH - 17, HEIGHT - 17), radius=22, outline=(255, 240, 180, 160), width=2)
        return
    if style == "neon":
        neon = _mix(accent, (120, 255, 220), 0.55) + (255,)
        draw.rounded_rectangle((8, 8, WIDTH - 9, HEIGHT - 9), radius=26, outline=neon, width=4)
        draw.rounded_rectangle((14, 14, WIDTH - 15, HEIGHT - 15), radius=22, outline=neon[:3] + (80,), width=8)
        return
    if style == "ticket":
        # 角を切ったチケット風（多角形の外周）
        m = 18
        pts = [
            (m, 0),
            (WIDTH - m, 0),
            (WIDTH - 1, m),
            (WIDTH - 1, HEIGHT - m),
            (WIDTH - m, HEIGHT - 1),
            (m, HEIGHT - 1),
            (0, HEIGHT - m),
            (0, m),
        ]
        draw.polygon(pts, outline=_mix(accent, (255, 255, 255), 0.4) + (230,))
        draw.line([(40, 12), (40, HEIGHT - 12)], fill=(255, 255, 255, 70), width=2)
        return
    if style == "pixel":
        col = _mix(accent, (255, 255, 255), 0.45) + (230,)
        draw.rectangle((8, 8, WIDTH - 9, HEIGHT - 9), outline=col, width=6)
        for x in range(8, WIDTH - 8, 24):
            draw.rectangle((x, 8, min(x + 10, WIDTH - 9), 14), fill=col)
            draw.rectangle((x, HEIGHT - 15, min(x + 10, WIDTH - 9), HEIGHT - 9), fill=col)
        return
    if style == "silver":
        col = (200, 210, 220, 240)
        draw.rounded_rectangle((6, 6, WIDTH - 7, HEIGHT - 7), radius=28, outline=col, width=6)
        draw.rounded_rectangle((14, 14, WIDTH - 15, HEIGHT - 15), radius=22, outline=(255, 255, 255, 100), width=2)
        return
    if style == "rose":
        col = (230, 120, 150, 240)
        draw.rounded_rectangle((6, 6, WIDTH - 7, HEIGHT - 7), radius=30, outline=col, width=6)
        for ox, oy in ((30, 30), (WIDTH - 30, 30), (30, HEIGHT - 30), (WIDTH - 30, HEIGHT - 30)):
            draw.ellipse((ox - 7, oy - 7, ox + 7, oy + 7), fill=col)
        return
    if style == "wave":
        col = _mix(accent, (255, 255, 255), 0.4) + (210,)
        draw.rounded_rectangle((8, 8, WIDTH - 9, HEIGHT - 9), radius=40, outline=col, width=4)
        for x in range(40, WIDTH - 40, 28):
            draw.arc((x, 4, x + 28, 28), 200, 340, fill=col, width=3)
            draw.arc((x, HEIGHT - 28, x + 28, HEIGHT - 4), 20, 160, fill=col, width=3)
        return
    if style == "bevel":
        draw.rounded_rectangle((6, 6, WIDTH - 7, HEIGHT - 7), radius=20, outline=(255, 255, 255, 200), width=4)
        draw.rounded_rectangle((10, 10, WIDTH - 11, HEIGHT - 11), radius=18, outline=(0, 0, 0, 120), width=4)
        return
    if style == "dash":
        col = _mix(accent, (255, 255, 255), 0.5) + (220,)
        for x in range(20, WIDTH - 20, 28):
            draw.line([(x, 10), (x + 14, 10)], fill=col, width=4)
            draw.line([(x, HEIGHT - 10), (x + 14, HEIGHT - 10)], fill=col, width=4)
        for y in range(20, HEIGHT - 20, 28):
            draw.line([(10, y), (10, y + 14)], fill=col, width=4)
            draw.line([(WIDTH - 10, y), (WIDTH - 10, y + 14)], fill=col, width=4)
        return
    if style == "bold":
        draw.rounded_rectangle(
            (4, 4, WIDTH - 5, HEIGHT - 5),
            radius=24,
            outline=_mix(accent, (255, 255, 255), 0.3) + (255,),
            width=14,
        )
        return
    if style == "inset":
        draw.rounded_rectangle((10, 10, WIDTH - 11, HEIGHT - 11), radius=26, outline=(0, 0, 0, 140), width=8)
        draw.rounded_rectangle((18, 18, WIDTH - 19, HEIGHT - 19), radius=20, outline=(255, 255, 255, 90), width=2)
        return
    if style == "ribbon":
        col = _mix(accent, (255, 120, 160), 0.4) + (240,)
        draw.rounded_rectangle((8, 8, WIDTH - 9, HEIGHT - 9), radius=22, outline=col, width=5)
        draw.polygon([(0, 40), (36, 40), (36, 90), (0, 110)], fill=col)
        draw.polygon([(WIDTH - 1, 40), (WIDTH - 37, 40), (WIDTH - 37, 90), (WIDTH - 1, 110)], fill=col)
        return
    if style == "corner":
        col = _mix(accent, (255, 255, 255), 0.45) + (230,)
        draw.rounded_rectangle((10, 10, WIDTH - 11, HEIGHT - 11), radius=16, outline=col, width=3)
        for ox, oy, dx, dy in (
            (10, 10, 1, 1),
            (WIDTH - 11, 10, -1, 1),
            (10, HEIGHT - 11, 1, -1),
            (WIDTH - 11, HEIGHT - 11, -1, -1),
        ):
            draw.line([(ox, oy + dy * 40), (ox, oy), (ox + dx * 40, oy)], fill=col, width=6)
        return
    if style == "glow":
        glow = _mix(accent, (180, 220, 255), 0.5)
        for w, a in ((18, 40), (12, 80), (6, 160)):
            draw.rounded_rectangle(
                (8, 8, WIDTH - 9, HEIGHT - 9),
                radius=30,
                outline=glow + (a,),
                width=w,
            )
        return
    if style == "film":
        col = (30, 30, 30, 230)
        draw.rectangle((0, 0, 36, HEIGHT - 1), fill=col)
        draw.rectangle((WIDTH - 37, 0, WIDTH - 1, HEIGHT - 1), fill=col)
        for y in range(12, HEIGHT, 28):
            draw.rectangle((8, y, 28, y + 14), fill=(220, 220, 220, 200))
            draw.rectangle((WIDTH - 29, y, WIDTH - 9, y + 14), fill=(220, 220, 220, 200))
        return
    if style == "scallop":
        col = _mix(accent, (255, 200, 220), 0.45) + (220,)
        for x in range(20, WIDTH - 10, 30):
            draw.arc((x, 2, x + 30, 32), 0, 180, fill=col, width=3)
            draw.arc((x, HEIGHT - 32, x + 30, HEIGHT - 2), 180, 360, fill=col, width=3)
        return
    if style == "tech":
        col = (80, 220, 255, 230)
        draw.rectangle((8, 8, WIDTH - 9, HEIGHT - 9), outline=col, width=3)
        draw.line([(8, 48), (48, 8)], fill=col, width=3)
        draw.line([(WIDTH - 9, 48), (WIDTH - 49, 8)], fill=col, width=3)
        draw.line([(8, HEIGHT - 49), (48, HEIGHT - 9)], fill=col, width=3)
        draw.line([(WIDTH - 9, HEIGHT - 49), (WIDTH - 49, HEIGHT - 9)], fill=col, width=3)
        return
    if style == "wood":
        col = (140, 100, 60, 230)
        draw.rounded_rectangle((6, 6, WIDTH - 7, HEIGHT - 7), radius=18, outline=col, width=10)
        draw.rounded_rectangle((16, 16, WIDTH - 17, HEIGHT - 17), radius=12, outline=(200, 160, 100, 120), width=2)
        return


def confirm_and_save(
    store: FanpointStore,
    user_id: int,
    *,
    games: str = "",
    activity: str = "",
    blurb: str = "",
    intro: str = "",  # 旧互換
    bg_id: str,
    frame_id: str,
    seal_ids: list[str],
    shoulder_ids: list[int],
) -> tuple[bool, str]:
    """確定保存。初回無料／再生成は課金。戻り値 (ok, code)。"""
    user = store.user(user_id)
    card = ensure_card(user)
    owned_seals = seal_mod.owned_ids(user)
    clean_seals = [s for s in seal_ids if s in owned_seals][: cfg.FANPOINT_CARD_SEAL_MAX]
    if bg_id not in BUILTIN_BACKGROUNDS:
        bg_id = BG_NONE
    if frame_id not in BUILTIN_FRAMES:
        frame_id = FRAME_NONE
    games_s = _clip_field(games, cfg.FANPOINT_CARD_GAMES_MAX)
    activity_s = _clip_field(activity, cfg.FANPOINT_CARD_ACTIVITY_MAX)
    blurb_s = _clip_field(blurb or intro, cfg.FANPOINT_CARD_BLURB_MAX)
    created = bool(card.get("created"))
    if created:
        price = int(cfg.FANPOINT_CARD_REGEN_PRICE)
        if price > 0 and not spend_total(store, user_id, price):
            return False, "no_pts"
        user = store.user(user_id)
        card = ensure_card(user)
    card["created"] = True
    card["games"] = games_s
    card["activity"] = activity_s
    card["blurb"] = blurb_s
    card["intro"] = blurb_s  # 旧キー互換（読み出しは ensure_card で移行）
    card["bg_id"] = bg_id
    card["frame_id"] = frame_id
    card["seal_ids"] = clean_seals
    card["shoulder_ids"] = [int(x) for x in shoulder_ids[: cfg.FANPOINT_CARD_SHOULDER_MAX]]
    store.save()
    return True, "ok"
