"""仮シールの投入／削除。本番は FANPOINT_CARD_DEMO_SEED=0 のまま。

ID は必ず demo-seal- で始める。本番カタログに残さないこと。
"""

from __future__ import annotations

import io

from fanpoint import config as cfg
from fanpoint.seals import add_seal_bytes
from fanpoint.shop_catalog import KIND_SEAL, get_catalog
from logging_config import get_logger

logger = get_logger(__name__)

DEMO_PREFIX = "demo-seal-"

# (id, label, category, price, gift_only, fill_rgb)
_DEMO_SEALS: list[tuple[str, str, str, int, bool, tuple[int, int, int]]] = [
    (f"{DEMO_PREFIX}veteran", "古参（仮）", "古参", 0, True, (120, 90, 40)),
    (f"{DEMO_PREFIX}genshin", "原神（仮）", "ゲーム", 15, False, (40, 110, 140)),
    (f"{DEMO_PREFIX}fps", "FPS（仮）", "ゲーム", 15, False, (90, 50, 110)),
    (f"{DEMO_PREFIX}cat", "ねこ（仮）", "動物", 10, False, (200, 140, 160)),
    (f"{DEMO_PREFIX}dog", "いぬ（仮）", "動物", 10, False, (180, 140, 90)),
    (f"{DEMO_PREFIX}star", "スター（仮）", "その他", 10, False, (200, 170, 60)),
]


def _make_badge_png(fill: tuple[int, int, int], *, size: int = 256) -> bytes:
    """仮用のベタ塗り素材（縁取りは seal 加工側で付く）。"""
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (size, size), fill + (255,))
    draw = ImageDraw.Draw(img)
    cx = cy = size // 2
    draw.ellipse((cx - 36, cy - 36, cx + 36, cy + 36), fill=(255, 255, 255, 230))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def seed_demo_seals_if_enabled() -> int:
    """フラグONなら未登録の仮シールを追加。既存 demo は画像だけ縁取り込みで差し替え。"""
    if not cfg.FANPOINT_CARD_DEMO_SEED:
        return 0
    from fanpoint.seals import circular_mask_png

    catalog = get_catalog()
    added = 0
    refreshed = 0
    for sid, label, category, price, gift_only, fill in _DEMO_SEALS:
        raw = _make_badge_png(fill)
        existing = catalog.get(sid)
        if existing is not None:
            file_name = str(existing.get("file") or f"{sid}.png")
            dest = cfg.FANPOINT_SEAL_DIR / file_name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(circular_mask_png(raw))
            # 既存 demo の gift_only も揃える
            existing["gift_only"] = bool(gift_only)
            existing["price"] = int(price)
            existing["category"] = category
            existing.pop("theme", None)
            catalog.upsert(existing)
            refreshed += 1
            continue
        add_seal_bytes(
            raw,
            filename=f"{sid}.png",
            label=label,
            price=price,
            category=category,
            item_id=sid,
            gift_only=gift_only,
        )
        added += 1
    if added or refreshed:
        logger.info(
            "仮シールを更新した: 追加 %s／画像差替 %s（FANPOINT_CARD_DEMO_SEED）",
            added,
            refreshed,
        )
    return added


def purge_demo_seals() -> int:
    """demo-seal-* をカタログ・ファイル・全ユーザー所持から削除。"""
    from fanpoint.seals import scrub_seal_from_users
    from fanpoint.storage import get_store

    catalog = get_catalog()
    removed_ids: list[str] = []
    for row in list(catalog.items_by_kind(KIND_SEAL)):
        sid = str(row.get("id") or "")
        if not sid.startswith(DEMO_PREFIX):
            continue
        file_name = str(row.get("file") or "")
        catalog.remove(sid)
        if file_name:
            path = cfg.FANPOINT_SEAL_DIR / file_name
            try:
                if path.is_file():
                    path.unlink()
            except OSError:
                logger.warning("仮シールファイル削除失敗 id=%s", sid, exc_info=True)
        removed_ids.append(sid)
    if removed_ids:
        scrub_seal_from_users(get_store(), removed_ids)
        logger.info("仮シールを削除した: %s 件", len(removed_ids))
    return len(removed_ids)
