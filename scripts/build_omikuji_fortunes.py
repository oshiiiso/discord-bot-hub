"""手書き運勢文言から fanpoint/omikuji_fortunes.py を組み立てる。"""

from __future__ import annotations

from pathlib import Path

from _omi_rank_chodai import TEXTS as CHODAI
from _omi_rank_chukichi import TEXTS as CHUKICHI
from _omi_rank_daikichi import TEXTS as DAIKICHI
from _omi_rank_daikyo import TEXTS as DAIKYO
from _omi_rank_kichi import TEXTS as KICHI
from _omi_rank_kyo import TEXTS as KYO
from _omi_rank_shokichi import TEXTS as SHOKICHI
from _omi_rank_suekichi import TEXTS as SUEKICHI

RANKS = [
    ("大凶", DAIKYO),
    ("凶", KYO),
    ("末吉", SUEKICHI),
    ("吉", KICHI),
    ("小吉", SHOKICHI),
    ("中吉", CHUKICHI),
    ("大吉", DAIKICHI),
    ("超大吉", CHODAI),
]


def main() -> None:
    for name, texts in RANKS:
        assert len(texts) == 100, (name, len(texts))
        assert len(set(texts)) == 100, name

    path = Path(__file__).resolve().parents[1] / "fanpoint" / "omikuji_fortunes.py"
    chunks: list[str] = [
        '"""おみくじ運勢（点数帯）と一言テンプレ。',
        "",
        "文言はネガティブにしない。運営やBotが何かを贈る／教えるように読める表現は使わない。",
        "手書きの自然な日本語（絵文字可）。機械連結で量産しない。",
        '"""',
        "",
        "from __future__ import annotations",
        "",
        "import random",
        "from typing import NamedTuple",
        "",
        "# 相対位置 0.0〜1.0（pts を MIN〜MAX で正規化した値）。上端は次の下限まで。",
        "_RANK_BANDS: tuple[tuple[str, float], ...] = (",
        '    ("大凶", 0.00),',
        '    ("凶", 0.08),',
        '    ("末吉", 0.20),',
        '    ("吉", 0.36),',
        '    ("小吉", 0.52),',
        '    ("中吉", 0.68),',
        '    ("大吉", 0.82),',
        '    ("超大吉", 0.94),',
        ")",
        "",
        "FORTUNE_TEXTS: dict[str, tuple[str, ...]] = {",
    ]
    for name, texts in RANKS:
        chunks.append(f'    "{name}": (')
        for s in texts:
            chunks.append(f"        {s!r},")
        chunks.append("    ),")
    chunks.append("}")
    chunks.append("")
    chunks.append(
        '''
class OmikujiFortune(NamedTuple):
    rank: str
    text: str


def rank_for_pts(pts: int, lo: int, hi: int) -> str:
    """付与 pt を MIN〜MAX の相対位置で運勢名に変換。"""
    if hi <= lo:
        return "吉"
    t = (int(pts) - int(lo)) / float(hi - lo)
    if t < 0:
        t = 0.0
    if t > 1:
        t = 1.0
    chosen = _RANK_BANDS[0][0]
    for name, start in _RANK_BANDS:
        if t >= start:
            chosen = name
        else:
            break
    return chosen


def pick_text(rank: str, *, rng: random.Random | None = None) -> str:
    texts = FORTUNE_TEXTS.get(rank) or FORTUNE_TEXTS["吉"]
    r = rng or random
    return r.choice(texts)


def fortune_for_pts(
    pts: int, lo: int, hi: int, *, rng: random.Random | None = None
) -> OmikujiFortune:
    rank = rank_for_pts(pts, lo, hi)
    return OmikujiFortune(rank=rank, text=pick_text(rank, rng=rng))


def rank_band_stats(lo: int, hi: int) -> list[tuple[str, int, int, int, float]]:
    """各運勢の (name, pts_lo, pts_hi, count, ratio)。整数 pt を走査。"""
    if hi < lo:
        lo, hi = hi, lo
    buckets: dict[str, list[int]] = {name: [] for name, _ in _RANK_BANDS}
    for pts in range(int(lo), int(hi) + 1):
        buckets[rank_for_pts(pts, lo, hi)].append(pts)
    total = max(1, int(hi) - int(lo) + 1)
    rows: list[tuple[str, int, int, int, float]] = []
    for name, _ in _RANK_BANDS:
        pts_list = buckets[name]
        if not pts_list:
            rows.append((name, 0, 0, 0, 0.0))
            continue
        rows.append(
            (name, pts_list[0], pts_list[-1], len(pts_list), len(pts_list) / total)
        )
    return rows
'''.lstrip("\n")
    )
    path.write_text("\n".join(chunks) + "\n", encoding="utf-8")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
