"""プロフィールカード用シール（購入所持・円形マスク＋シール縁取り）。"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fanpoint import config as cfg
from fanpoint.points import spend_total
from fanpoint.shop_catalog import (
    KIND_SEAL,
    allocate_item_id,
    allocate_unique_label,
    get_catalog,
    slugify,
)
from fanpoint.storage import FanpointStore
from logging_config import get_logger

logger = get_logger(__name__)

_ID_SAFE = re.compile(r"[^a-zA-Z0-9_-]+")

# シール風白縁・細い外枠（出力サイズに対する比率）
_RIM_RATIO = 0.065  # 旧 0.09 より細め
_EDGE_RATIO = 0.015
_RIM_RGBA = (252, 250, 246, 255)
_EDGE_RGBA = (210, 205, 198, 255)


@dataclass(frozen=True)
class SealItem:
    id: str
    label: str
    price: int
    file: str
    category: str
    gift_only: bool = False

    @property
    def path(self) -> Path:
        return cfg.FANPOINT_SEAL_DIR / self.file


def ensure_user_seals(user: dict[str, Any]) -> None:
    if "seals_owned" not in user or not isinstance(user.get("seals_owned"), list):
        user["seals_owned"] = []


def owned_ids(user: dict[str, Any]) -> set[str]:
    ensure_user_seals(user)
    return {str(x) for x in user["seals_owned"] if x}


def circular_mask_png(raw: bytes, *, size: int | None = None) -> bytes:
    """中央基準で正方形に切り、円形マスク＋シール風縁取りした PNG を返す。"""
    from PIL import Image, ImageDraw

    out_size = int(size or cfg.FANPOINT_SEAL_SIZE_PX)
    out_size = max(32, min(512, out_size))
    edge = max(1, int(round(out_size * _EDGE_RATIO)))
    rim = max(2, int(round(out_size * _RIM_RATIO)))
    # 縁の内側に本画像。最低でも中心が残るように
    pad = edge + rim
    content = max(8, out_size - pad * 2)

    with Image.open(io.BytesIO(raw)) as im:
        im = im.convert("RGBA")
        w, h = im.size
        side = min(w, h)
        left = (w - side) // 2
        top = (h - side) // 2
        cropped = im.crop((left, top, left + side, top + side))
        cropped = cropped.resize((content, content), Image.Resampling.LANCZOS)

    out = Image.new("RGBA", (out_size, out_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(out)
    # 外側の細い枠 → 白縁 → 円形コンテンツ
    draw.ellipse((0, 0, out_size - 1, out_size - 1), fill=_EDGE_RGBA)
    draw.ellipse((edge, edge, out_size - 1 - edge, out_size - 1 - edge), fill=_RIM_RGBA)

    content_mask = Image.new("L", (content, content), 0)
    ImageDraw.Draw(content_mask).ellipse((0, 0, content - 1, content - 1), fill=255)
    content_round = Image.new("RGBA", (content, content), (0, 0, 0, 0))
    content_round.paste(cropped, (0, 0), mask=content_mask)
    out.alpha_composite(content_round, (pad, pad))

    # 本画像と白縁の境にごく薄いライン（シール感）
    inner = pad - 1
    if inner > edge:
        draw.ellipse(
            (inner, inner, out_size - 1 - inner, out_size - 1 - inner),
            outline=(230, 225, 218, 180),
            width=max(1, edge),
        )

    buf = io.BytesIO()
    out.save(buf, format="PNG")
    return buf.getvalue()


def _item_from_row(row: dict[str, Any]) -> SealItem | None:
    try:
        sid = str(row.get("id") or "").strip()
        file_name = str(row.get("file") or "").strip()
        if not sid or not file_name:
            return None
        price = int(row.get("price") or 0)
        label = str(row.get("label") or sid).strip() or sid
        # 新: category／旧: theme
        category = str(row.get("category") or row.get("theme") or "").strip()
        gift_only = bool(row.get("gift_only"))
        return SealItem(
            id=sid,
            label=label,
            price=max(0, price),
            file=file_name,
            category=category,
            gift_only=gift_only,
        )
    except (TypeError, ValueError):
        return None


def list_seals() -> list[SealItem]:
    items: list[SealItem] = []
    for row in get_catalog().items_by_kind(KIND_SEAL):
        item = _item_from_row(row)
        if item is not None:
            items.append(item)
    return items


def list_buyable_seals() -> list[SealItem]:
    """ショップ購入対象（gift_only 以外）。"""
    return [s for s in list_seals() if not s.gift_only]


def get_seal(seal_id: str) -> SealItem | None:
    row = get_catalog().get(str(seal_id))
    if not row or str(row.get("kind") or "") != KIND_SEAL:
        return None
    return _item_from_row(row)


def add_seal_bytes(
    raw: bytes,
    *,
    filename: str,
    label: str | None = None,
    price: int | None = None,
    category: str = "",
    item_id: str | None = None,
    gift_only: bool = False,
) -> SealItem:
    """円形マスク＋シール縁取りして保存し、カタログへ登録。"""
    png = circular_mask_png(raw)
    catalog = get_catalog()
    stem = Path(filename or "seal").stem
    base = slugify(item_id or label or stem)[:40] or "seal"
    if not base.startswith("seal"):
        base = f"seal-{base}"
    sid = allocate_item_id(catalog, (item_id or base)[:64])
    root = cfg.FANPOINT_SEAL_DIR
    root.mkdir(parents=True, exist_ok=True)
    file_name = f"{sid}.png"
    dest = root / file_name
    dest.write_bytes(png)
    wanted = (label or stem or sid).strip()[:80] or sid
    existing = [s.label for s in list_seals()]
    display = allocate_unique_label(existing, wanted, max_len=80)
    row = {
        "id": sid,
        "kind": KIND_SEAL,
        "label": display,
        "price": int(price if price is not None else cfg.FANPOINT_SEAL_PRICE_DEFAULT),
        "file": file_name,
        "category": (category or "").strip()[:40],
        "gift_only": bool(gift_only),
    }
    catalog.upsert(row)
    logger.info(
        "シール追加 id=%s file=%s price=%s gift_only=%s",
        sid,
        file_name,
        row["price"],
        row["gift_only"],
    )
    item = _item_from_row(row)
    assert item is not None
    return item


def _append_owned(store: FanpointStore, user_id: int, seal_id: str) -> None:
    user = store.user(user_id)
    ensure_user_seals(user)
    if seal_id not in user["seals_owned"]:
        user["seals_owned"].append(seal_id)
        store.save()


def buy_seal(store: FanpointStore, user_id: int, seal_id: str) -> tuple[bool, str]:
    """購入して所持。戻り値 (ok, code)。code は ok / not_found / owned / no_pts / gift_only。"""
    item = get_seal(seal_id)
    if item is None:
        return False, "not_found"
    if item.gift_only:
        return False, "gift_only"
    if item.id in owned_ids(store.user(user_id)):
        return False, "owned"
    if item.price > 0 and not spend_total(store, user_id, item.price):
        return False, "no_pts"
    _append_owned(store, user_id, item.id)
    return True, "ok"


def gift_seal(store: FanpointStore, user_id: int, seal_id: str) -> tuple[bool, str]:
    """運営付与（Ptなし・DMなし）。戻り値 (ok, code)。code は ok / not_found / owned。"""
    item = get_seal(seal_id)
    if item is None:
        return False, "not_found"
    if item.id in owned_ids(store.user(user_id)):
        return False, "owned"
    _append_owned(store, user_id, item.id)
    logger.info("シール付与 seal=%s user=%s", item.id, user_id)
    return True, "ok"


def take_seal(store: FanpointStore, user_id: int, seal_id: str) -> tuple[bool, str]:
    """ユーザー1人からシール所持を外す（カード装備も掃除）。Pt返還なし。`pet take` と同型。"""
    item = get_seal(seal_id)
    if item is None:
        return False, "not_found"
    user = store.user(user_id)
    ensure_user_seals(user)
    sid = item.id
    if sid not in owned_ids(user):
        return False, "not_owned"
    user["seals_owned"] = [x for x in user["seals_owned"] if str(x) != sid]
    card = user.get("profile_card")
    if isinstance(card, dict):
        equipped = list(card.get("seal_ids") or [])
        card["seal_ids"] = [x for x in equipped if str(x) != sid]
    store.save()
    logger.info("シール回収 seal=%s user=%s", sid, user_id)
    return True, "ok"


# 旧名互換
ungift_seal = take_seal



def update_seal(
    seal_id: str,
    *,
    label: str | None = None,
    price: int | None = None,
    category: str | None = None,
    gift_only: bool | None = None,
) -> SealItem | None:
    """既存シールのメタを更新。存在しなければ None。"""
    catalog = get_catalog()
    row = catalog.get(str(seal_id).strip())
    if not row or str(row.get("kind") or "") != KIND_SEAL:
        return None
    updated = dict(row)
    if label is not None and label.strip():
        sid = str(seal_id).strip()
        existing = [s.label for s in list_seals() if s.id != sid]
        updated["label"] = allocate_unique_label(
            existing, label.strip()[:80], max_len=80
        )
    if price is not None:
        updated["price"] = max(0, int(price))
    if category is not None:
        updated["category"] = category.strip()[:40]
    elif "category" not in updated:
        updated["category"] = str(updated.get("theme") or "").strip()[:40]
    updated.pop("theme", None)
    if gift_only is not None:
        updated["gift_only"] = bool(gift_only)
    catalog.upsert(updated)
    item = _item_from_row(updated)
    assert item is not None
    logger.info(
        "シール更新 id=%s label=%s price=%s gift_only=%s",
        item.id,
        item.label,
        item.price,
        item.gift_only,
    )
    return item


def scrub_seal_from_users(store: FanpointStore, seal_ids: set[str] | list[str]) -> int:
    """全ユーザーの所持・カード装備から指定シールIDを除去。変更ユーザー数を返す。"""
    targets = {str(x) for x in seal_ids if x}
    if not targets:
        return 0
    changed = 0
    users = store.data.get("users") or {}
    for _key, user in users.items():
        if not isinstance(user, dict):
            continue
        touched = False
        ensure_user_seals(user)
        before = list(user["seals_owned"])
        user["seals_owned"] = [x for x in before if str(x) not in targets]
        if len(user["seals_owned"]) != len(before):
            touched = True
        card = user.get("profile_card")
        if isinstance(card, dict):
            equipped = list(card.get("seal_ids") or [])
            cleaned = [x for x in equipped if str(x) not in targets]
            if cleaned != equipped:
                card["seal_ids"] = cleaned
                touched = True
        if touched:
            changed += 1
    if changed:
        store.save()
        logger.info("シール所持掃除 ids=%s users=%s", sorted(targets), changed)
    return changed


def delete_seal(store: FanpointStore, seal_id: str) -> tuple[bool, str]:
    """カタログ・ファイル・全ユーザー所持から削除。戻り値 (ok, code)。"""
    item = get_seal(seal_id)
    if item is None:
        return False, "not_found"
    sid = item.id
    get_catalog().remove(sid)
    try:
        if item.path.is_file():
            item.path.unlink()
    except OSError:
        logger.warning("シールファイル削除失敗 id=%s", sid, exc_info=True)
    scrub_seal_from_users(store, {sid})
    logger.info("シール削除 id=%s", sid)
    return True, "ok"


def owned_labels(user: dict[str, Any], *, limit: int = 8) -> list[str]:
    """所持シールの表示名（管理 show 用）。"""
    ids = list(owned_ids(user))
    labels: list[str] = []
    for sid in ids:
        item = get_seal(sid)
        labels.append(item.label if item else f"{sid}?")
        if len(labels) >= limit:
            break
    return labels


def load_seal_image(seal_id: str):
    """PIL Image RGBA or None。"""
    from PIL import Image

    item = get_seal(seal_id)
    if item is None or not item.path.is_file():
        return None
    try:
        return Image.open(item.path).convert("RGBA")
    except OSError:
        logger.warning("シール画像を開けない id=%s", seal_id, exc_info=True)
        return None
