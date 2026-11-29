"""ランキング検証用シード（seed-rank / clear-seed）。"""

from __future__ import annotations

import random
from typing import Any

from fanpoint.points import ensure_balance_field
from fanpoint.storage import FanpointStore
from fanpoint.timeutil import month_key
from logging_config import get_logger

logger = get_logger(__name__)

# Discord 実 ID とぶつかりにくい検証専用帯（64bit 内）
SEED_UID_BASE = 9_000_000_000_000_000_000
RANK_SEEDS_KEY = "rank_seeds"


def seed_user_ids(store: FanpointStore) -> set[int]:
    raw = store.data.get(RANK_SEEDS_KEY) or {}
    if not isinstance(raw, dict):
        return set()
    out: set[int] = set()
    for key in raw:
        try:
            out.add(int(key))
        except (TypeError, ValueError):
            continue
    return out


def seed_label(store: FanpointStore | None, user_id: int) -> str | None:
    if store is None:
        return None
    raw = store.data.get(RANK_SEEDS_KEY) or {}
    if not isinstance(raw, dict):
        return None
    row = raw.get(str(user_id))
    if not isinstance(row, dict):
        return None
    label = str(row.get("label") or "").strip()
    return label or None


def expand_allowed_ids(
    store: FanpointStore,
    allowed: set[int] | frozenset[int] | None,
) -> set[int] | frozenset[int] | None:
    """在籍フィルタにシード仮想 ID を足す（ライブランキング表示用）。"""
    seeds = seed_user_ids(store)
    if not seeds or allowed is None:
        return allowed
    return set(allowed) | seeds


def clear_seed(store: FanpointStore) -> dict[str, Any]:
    """シード投入分を消し、実在ユーザーはスナップショットへ戻す。"""
    bag = store.data.get(RANK_SEEDS_KEY) or {}
    if not isinstance(bag, dict):
        bag = {}
    restored = 0
    removed_virtual = 0
    users = store.data.setdefault("users", {})
    for uid_s, meta in list(bag.items()):
        if not isinstance(meta, dict):
            continue
        try:
            uid = int(uid_s)
        except (TypeError, ValueError):
            continue
        if meta.get("virtual"):
            users.pop(uid_s, None)
            removed_virtual += 1
            continue
        user = users.get(uid_s)
        prev = meta.get("prev")
        if isinstance(user, dict) and isinstance(prev, dict):
            user["monthly"] = int(prev.get("monthly") or 0)
            user["total"] = int(prev.get("total") or 0)
            user["balance"] = int(prev.get("balance") or 0)
            user["monthly_month"] = str(prev.get("monthly_month") or month_key())
            restored += 1
        elif isinstance(user, dict) and meta.get("created_user"):
            users.pop(uid_s, None)
            removed_virtual += 1
    store.data[RANK_SEEDS_KEY] = {}
    store.save()
    summary = {
        "cleared": len(bag),
        "restored": restored,
        "removed_virtual": removed_virtual,
    }
    logger.info("debug clear-seed %s", summary)
    return summary


def seed_rank(
    store: FanpointStore,
    *,
    member_ids: list[int],
    count: int,
    monthly_max: int,
    total_max: int,
    clear_first: bool = True,
) -> dict[str, Any]:
    """ランキング負荷確認用に点を一括投入。

    member_ids: 実在・非Bot・非除外のユーザー ID（優先割り当て）。
    足りない分は仮想 ID。
    """
    if clear_first and (store.data.get(RANK_SEEDS_KEY) or {}):
        clear_seed(store)

    count = max(1, min(int(count), 500))
    monthly_max = max(1, int(monthly_max))
    total_max = max(monthly_max, int(total_max))

    real = list(dict.fromkeys(int(x) for x in member_ids))[:count]
    need_virtual = count - len(real)
    virtual_ids = [SEED_UID_BASE + i for i in range(1, need_virtual + 1)]
    targets = real + virtual_ids

    bag: dict[str, Any] = {}
    mk = month_key()
    for i, uid in enumerate(targets, start=1):
        uid_s = str(uid)
        is_virtual = uid >= SEED_UID_BASE
        user = store.user(uid)
        ensure_balance_field(user)
        created_user = (
            not is_virtual
            and int(user.get("monthly") or 0) == 0
            and int(user.get("total") or 0) == 0
            and int(user.get("balance") or 0) == 0
            and not user.get("daily")
            and not user.get("omikuji_day")
        )
        prev = {
            "monthly": int(user.get("monthly") or 0),
            "total": int(user.get("total") or 0),
            "balance": int(user.get("balance") or 0),
            "monthly_month": str(user.get("monthly_month") or ""),
        }
        monthly = random.randint(1, monthly_max)
        total = random.randint(monthly, total_max)
        balance = random.randint(0, total)
        user["monthly"] = monthly
        user["total"] = total
        user["balance"] = balance
        user["monthly_month"] = mk
        label = f"テストユーザー{i:03d}" if is_virtual else ""
        bag[uid_s] = {
            "virtual": is_virtual,
            "created_user": created_user and not is_virtual,
            "label": label,
            "prev": None if is_virtual else prev,
            "monthly": monthly,
            "total": total,
            "balance": balance,
        }

    store.data[RANK_SEEDS_KEY] = bag
    store.save()
    summary = {
        "count": len(targets),
        "real": len(real),
        "virtual": len(virtual_ids),
        "monthly_max": monthly_max,
        "total_max": total_max,
    }
    logger.info("debug seed-rank %s", summary)
    return summary
