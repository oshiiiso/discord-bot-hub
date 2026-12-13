"""ショップ商品カタログ（storage/fanpoint_shop.json）。"""

from __future__ import annotations

import json
import math
import re
import threading
from copy import deepcopy
from pathlib import Path
from typing import Any, Iterable

from fanpoint.config import (
    FANPOINT_COLOR_PRICE_DEFAULT,
    FANPOINT_COLOR_RENTAL_PRICE_DEFAULT,
    FANPOINT_SEAL_PRICE_DEFAULT,
    FANPOINT_SHOULDER_PRICE_DEFAULT,
    FANPOINT_SHOULDER_RENTAL_PRICE_DEFAULT,
    FANPOINT_SHOP_CATALOG_PATH,
)
from logging_config import get_logger

logger = get_logger(__name__)

_lock = threading.RLock()

KIND_COLOR = "color"
KIND_SHOULDER = "shoulder"
KIND_SEAL = "seal"
KIND_CARD_BG = "card_bg"
KIND_CARD_FRAME = "card_frame"
LEGACY_TITLE_KINDS = frozenset({"title_perm", "title_temp"})
KNOWN_KINDS = frozenset({KIND_COLOR, KIND_SHOULDER, KIND_SEAL, KIND_CARD_BG, KIND_CARD_FRAME})
# JSON・セレクト共通の並び（種別 → カテゴリ → id）
_KIND_SORT_ORDER = {
    KIND_COLOR: 0,
    KIND_SHOULDER: 1,
    KIND_CARD_BG: 2,
    KIND_CARD_FRAME: 3,
    KIND_SEAL: 4,
}

_EMPTY: dict[str, Any] = {"version": 1, "items": [], "migrated_from_env": False}


def _default_data() -> dict[str, Any]:
    return deepcopy(_EMPTY)


def item_category(item: dict[str, Any]) -> str:
    """カテゴリ欄。空は未分類。シールの旧キー `theme` も読む。"""
    raw = item.get("category")
    if raw is None or str(raw).strip() == "":
        raw = item.get("theme")
    return str(raw or "").strip()


def item_sort_key(item: dict[str, Any]) -> tuple[Any, ...]:
    """種別 → カテゴリ（空は後ろ）→ id。"""
    kind = str(item.get("kind") or "")
    cat = item_category(item)
    return (
        _KIND_SORT_ORDER.get(kind, 90),
        kind,
        0 if cat else 1,
        cat.casefold(),
        str(item.get("id") or "").casefold(),
    )


def sort_catalog_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(items, key=item_sort_key)


class ShopCatalog:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or FANPOINT_SHOP_CATALOG_PATH
        self._data = _default_data()
        self.load()

    def load(self) -> None:
        with _lock:
            if not self.path.exists():
                self._data = _default_data()
                return
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    raise ValueError("root not dict")
                data = _default_data()
                data.update(raw)
                if not isinstance(data.get("items"), list):
                    data["items"] = []
                self._data = data
            except Exception:
                logger.exception("fanpoint_shop.json の読み込みに失敗しました code=FP-SHOP-CATALOG-01")
                self._data = _default_data()
            purged = self._purge_legacy_titles_locked()
            reordered = self._sort_items_locked()
            if purged or reordered:
                self._write_locked()

    def _purge_legacy_titles_locked(self) -> int:
        items = self.items()
        kept = [x for x in items if str(x.get("kind") or "") not in LEGACY_TITLE_KINDS]
        removed = len(items) - len(kept)
        if removed:
            self._data["items"] = kept
            self._data["titles_purged"] = True
            logger.info("旧称号カタログを破棄した: %s 件", removed)
        return removed

    def _sort_items_locked(self) -> bool:
        items = self.items()
        ordered = sort_catalog_items(items)
        if items == ordered:
            return False
        self._data["items"] = ordered
        return True

    def _write_locked(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def save(self) -> None:
        with _lock:
            self._sort_items_locked()
            self._write_locked()

    @property
    def data(self) -> dict[str, Any]:
        return self._data

    def items(self) -> list[dict[str, Any]]:
        raw = self._data.get("items")
        if not isinstance(raw, list):
            return []
        return [x for x in raw if isinstance(x, dict)]

    def items_by_kind(self, kind: str) -> list[dict[str, Any]]:
        return [x for x in sort_catalog_items(self.items()) if str(x.get("kind") or "") == kind]

    def get(self, item_id: str) -> dict[str, Any] | None:
        for item in self.items():
            if str(item.get("id") or "") == item_id:
                return item
        return None

    def upsert(self, item: dict[str, Any]) -> None:
        item_id = str(item.get("id") or "").strip()
        if not item_id:
            raise ValueError("id required")
        with _lock:
            out: list[dict[str, Any]] = []
            replaced = False
            for old in self.items():
                if str(old.get("id") or "") == item_id:
                    out.append(dict(item))
                    replaced = True
                else:
                    out.append(old)
            if not replaced:
                out.append(dict(item))
            self._data["items"] = sort_catalog_items(out)
            self._write_locked()

    def remove(self, item_id: str) -> bool:
        with _lock:
            items = self.items()
            new_items = [x for x in items if str(x.get("id") or "") != item_id]
            if len(new_items) == len(items):
                return False
            self._data["items"] = sort_catalog_items(new_items)
            self._write_locked()
            return True


_catalog: ShopCatalog | None = None


def get_catalog() -> ShopCatalog:
    global _catalog
    if _catalog is None:
        _catalog = ShopCatalog()
    return _catalog


def reset_catalog_for_tests(path: Path) -> ShopCatalog:
    global _catalog
    _catalog = ShopCatalog(path)
    return _catalog


def slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9_-]+", "-", (text or "").strip().lower()).strip("-")
    return (s or "item")[:64]


def allocate_item_id(catalog: ShopCatalog, base: str) -> str:
    """未使用の商品IDを返す。base が空なら item。"""
    root = (base or "item").strip()[:64] or "item"
    if catalog.get(root) is None:
        return root
    for n in range(2, 10000):
        # 末尾に -n を足しても 64 文字以内に収める
        suffix = f"-{n}"
        cand = f"{root[: max(1, 64 - len(suffix))]}{suffix}"
        if catalog.get(cand) is None:
            return cand
    raise RuntimeError("unique item id exhausted")


def allocate_unique_label(
    existing: Iterable[str],
    base: str,
    *,
    max_len: int = 80,
) -> str:
    """表示名の重複を末尾 -2, -3… で避ける（ID と同じ流儀。大小無視）。"""
    root = (base or "").strip()[:max_len] or "名称なし"
    taken = {
        str(x).strip().casefold()
        for x in existing
        if str(x).strip()
    }
    if root.casefold() not in taken:
        return root
    for n in range(2, 10000):
        suffix = f"-{n}"
        cand = f"{root[: max(1, max_len - len(suffix))]}{suffix}"
        if cand.casefold() not in taken:
            return cand
    raise RuntimeError("unique label exhausted")


def find_by_role_id(catalog: ShopCatalog, *, kind: str, role_id: int) -> dict[str, Any] | None:
    for item in catalog.items_by_kind(kind):
        try:
            if int(item.get("role_id")) == role_id:
                return item
        except (TypeError, ValueError):
            continue
    return None


_MISSING = object()


def resolve_perm_rental_prices(
    *,
    price: int | None,
    rental_price: int | None,
    default_perm: int,
    default_rental: int,
) -> tuple[int, int]:
    """常設／1週間の値段を決める。

    - 両方あり → そのまま
    - 常設だけ → 1週間 = ceil(常設 / 3)
    - 1週間だけ → 常設 = 1週間 * 3
    - どちらもなし → 既定値
    """
    if price is not None and rental_price is not None:
        return max(0, int(price)), max(0, int(rental_price))
    if price is not None:
        perm = max(0, int(price))
        return perm, int(math.ceil(perm / 3)) if perm else 0
    if rental_price is not None:
        rental = max(0, int(rental_price))
        return rental * 3, rental
    return max(0, int(default_perm)), max(0, int(default_rental))


def pair_from_row(
    row: dict[str, Any],
    *,
    default_perm: int,
    default_rental: int,
) -> tuple[int, int] | None:
    """カタログ行から常設／期間を取る。片方欠けなら3倍ルールで補完。不正なら None。"""
    raw_price = row.get("price", _MISSING)
    raw_rental = row.get("rental_price", _MISSING)
    price: int | None
    rental: int | None
    try:
        if raw_price is _MISSING or raw_price is None or raw_price == "":
            price = None
        else:
            price = int(raw_price)
        if raw_rental is _MISSING or raw_rental is None or raw_rental == "":
            rental = None
        else:
            rental = int(raw_rental)
    except (TypeError, ValueError):
        return None
    if price is None and rental is None:
        price, rental = default_perm, default_rental
    else:
        price, rental = resolve_perm_rental_prices(
            price=price,
            rental_price=rental,
            default_perm=default_perm,
            default_rental=default_rental,
        )
    if price < 0 or rental < 0:
        return None
    return price, rental


def migrate_from_env_strings(
    catalog: ShopCatalog,
    *,
    color_raw: str = "",
) -> int:
    """旧カンマ区切り色文字列を取り込み。称号 env は取り込まない。追加件数。"""
    if catalog.data.get("migrated_from_env") and catalog.items():
        return 0
    if catalog.items():
        catalog.data["migrated_from_env"] = True
        catalog.save()
        return 0

    added = 0
    for part in str(color_raw or "").split(","):
        part = part.strip()
        if not part:
            continue
        emoji: str | None = None
        if "|" in part:
            part, emoji_raw = part.split("|", 1)
            emoji = emoji_raw.strip() or None
            part = part.strip()
        bits = part.split(":")
        if len(bits) < 2:
            continue
        try:
            role_id = int(bits[0].strip())
            price = int(bits[1].strip()) if bits[1].strip() else FANPOINT_COLOR_PRICE_DEFAULT
        except ValueError:
            continue
        label = bits[2].strip() if len(bits) >= 3 and bits[2].strip() else f"色 {role_id}"
        if role_id <= 0 or price < 0:
            continue
        item_id = f"color-{role_id}"
        if catalog.get(item_id):
            continue
        perm, rental = resolve_perm_rental_prices(
            price=price,
            rental_price=None,
            default_perm=FANPOINT_COLOR_PRICE_DEFAULT,
            default_rental=FANPOINT_COLOR_RENTAL_PRICE_DEFAULT,
        )
        catalog.upsert(
            {
                "kind": KIND_COLOR,
                "id": item_id,
                "role_id": role_id,
                "price": perm,
                "rental_price": rental,
                "label": label[:80],
                "emoji": emoji,
            }
        )
        added += 1

    catalog.data["migrated_from_env"] = True
    catalog.save()
    return added


_KIND_JA = {
    KIND_COLOR: "色",
    KIND_SHOULDER: "肩書き",
    KIND_SEAL: "シール",
}


def format_item_line(item: dict[str, Any], *, compact: bool = False) -> str:
    """compact=True は list 用（短く）。False は show 用（role 等も）。"""
    kind = str(item.get("kind") or "?")
    kind_ja = _KIND_JA.get(kind, kind)
    item_id = str(item.get("id") or "?")
    label = str(item.get("label") or item_id)
    price = item.get("price")
    rental = item.get("rental_price")
    role_id = item.get("role_id")
    if kind == KIND_COLOR:
        if compact:
            return f"`{item_id}` {kind_ja} {label}　常設 {price}／週 {rental}"
        emoji = item.get("emoji") or "-"
        return (
            f"`{item_id}` {kind_ja} {label}\n"
            f"常設 {price} Pt／1週間 {rental} Pt\n"
            f"role `{role_id}`／emoji {emoji}"
        )
    if kind == KIND_SHOULDER:
        if compact:
            return f"`{item_id}` {kind_ja} {label}　常設 {price}／週 {rental}"
        return (
            f"`{item_id}` {kind_ja} {label}\n"
            f"常設 {price} Pt／1週間 {rental} Pt\n"
            f"role `{role_id}`"
        )
    if kind == KIND_SEAL:
        gift = " 付与専用" if item.get("gift_only") else ""
        cat = item_category(item) or ""
        if compact:
            cat_bit = f"／{cat}" if cat else ""
            return f"`{item_id}` {kind_ja} {label}　{price} Pt{cat_bit}{gift}"
        cat_bit = f"\nカテゴリ {cat}" if cat else ""
        return f"`{item_id}` {kind_ja} {label}\n{price} Pt{gift}{cat_bit}"
    cat = item_category(item) or ""
    if compact:
        cat_bit = f"／{cat}" if cat else ""
        return f"`{item_id}` {kind_ja} {label}　{price} Pt{cat_bit}"
    cat_bit = f"\nカテゴリ {cat}" if cat else ""
    return f"`{item_id}` {kind_ja} {label}\n{price} Pt{cat_bit}"


def reprice_to_env_defaults(catalog: ShopCatalog | None = None) -> dict[str, int]:
    """色・肩書き・シールの値段を現行 env 既定へ一括上書き。戻り値は種別ごとの更新件数。"""
    cat = catalog or get_catalog()
    counts = {KIND_COLOR: 0, KIND_SHOULDER: 0, KIND_SEAL: 0}
    with _lock:
        for item in cat.items():
            if not isinstance(item, dict):
                continue
            kind = str(item.get("kind") or "")
            if kind == KIND_COLOR:
                item["price"] = int(FANPOINT_COLOR_PRICE_DEFAULT)
                item["rental_price"] = int(FANPOINT_COLOR_RENTAL_PRICE_DEFAULT)
                counts[KIND_COLOR] += 1
            elif kind == KIND_SHOULDER:
                item["price"] = int(FANPOINT_SHOULDER_PRICE_DEFAULT)
                item["rental_price"] = int(FANPOINT_SHOULDER_RENTAL_PRICE_DEFAULT)
                counts[KIND_SHOULDER] += 1
            elif kind == KIND_SEAL:
                if item.get("gift_only"):
                    continue
                item["price"] = int(FANPOINT_SEAL_PRICE_DEFAULT)
                counts[KIND_SEAL] += 1
        cat.save()
    logger.info(
        "カタログ値段を既定へ一括更新しました color=%s shoulder=%s seal=%s",
        counts[KIND_COLOR],
        counts[KIND_SHOULDER],
        counts[KIND_SEAL],
    )
    return counts

