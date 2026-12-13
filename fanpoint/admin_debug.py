"""開発用ヘルパー（所持一括付与など）。"""

from __future__ import annotations

from typing import Any

from fanpoint import arts
from fanpoint import pets
from fanpoint import profile_card as card
from fanpoint import seals as seal_mod
from fanpoint import shop_colors
from fanpoint import shop_shoulders
from fanpoint.storage import FanpointStore
from fanpoint.timeutil import month_key, now
from logging_config import get_logger

logger = get_logger(__name__)

# リセット検証用の目安点（既存より低ければ底上げ）
_DEFAULT_MONTHLY = 100
_DEFAULT_TOTAL = 500


def grant_all(
    store: FanpointStore,
    user_id: int,
    *,
    monthly: int = _DEFAULT_MONTHLY,
    total: int = _DEFAULT_TOTAL,
    pet_limit: int | None = None,
) -> dict[str, Any]:
    """指定ユーザーにカタログ／プール上の所持を一括付与（Ptは底上げ）。

    - シール: 全件（gift_only 含む）
    - ペット: ガチャ側を最大 pet_limit 件（None なら全件）
    - 色・肩書き: カタログ全件の所持（装備は触らない）
    - カード: created=True の最低限状態（未設定なら）
    """
    user = store.user(user_id)
    shop_colors.ensure_color_fields(user)
    shop_shoulders.ensure_shoulder_fields(user)
    pets.ensure_pet_fields(user)
    arts.ensure_art_fields(user)
    seal_mod.ensure_user_seals(user)

    mk = month_key()
    if user.get("monthly_month") != mk:
        user["monthly"] = 0
        user["monthly_month"] = mk
    from fanpoint.points import ensure_balance_field

    ensure_balance_field(user)
    user["monthly"] = max(int(user.get("monthly") or 0), int(monthly))
    user["total"] = max(int(user.get("total") or 0), int(total))
    user["balance"] = max(int(user.get("balance") or 0), int(total))

    seals = seal_mod.list_seals()
    seal_ids = {s.id for s in seals}
    owned_seals = seal_mod.owned_ids(user)
    seals_added = sorted(seal_ids - owned_seals)
    user["seals_owned"] = sorted(owned_seals | seal_ids)

    gacha = pets.gacha_entries()
    if pet_limit is not None:
        gacha = gacha[: max(0, int(pet_limit))]
    have_pets = pets.owned_ids(user)
    pets_added: list[str] = []
    stamp = now().isoformat()
    for entry in gacha:
        if entry.id in have_pets:
            continue
        user["pets_owned"].append({"id": entry.id, "obtained_at": stamp})
        have_pets.add(entry.id)
        pets_added.append(entry.id)

    art_gacha = arts.gacha_entries()
    have_arts = arts.owned_ids(user)
    arts_added: list[str] = []
    for entry in art_gacha:
        if entry.id in have_arts:
            continue
        user["arts_owned"].append({"id": entry.id, "obtained_at": stamp})
        have_arts.add(entry.id)
        arts_added.append(entry.id)

    color_ids = {item.role_id for item in shop_colors.color_items()}
    owned_colors = shop_colors.owned_ids(user)
    colors_added = sorted(color_ids - owned_colors)
    user["colors_owned"] = sorted(owned_colors | color_ids)

    shoulder_ids = {item.role_id for item in shop_shoulders.shoulder_items()}
    owned_shoulders = shop_shoulders.owned_ids(user)
    shoulders_added = sorted(shoulder_ids - owned_shoulders)
    user["shoulders_owned"] = sorted(owned_shoulders | shoulder_ids)

    pc = user.get("profile_card")
    card_touched = False
    if not isinstance(pc, dict):
        user["profile_card"] = {
            "created": True,
            "games": "debug",
            "activity": "いつでも",
            "blurb": "debug grant-all",
            "intro": "debug grant-all",
            "bg_id": card.BG_NONE,
            "frame_id": card.FRAME_NONE,
            "seal_ids": [],
            "shoulder_ids": [],
        }
        card_touched = True
    elif not pc.get("created"):
        pc["created"] = True
        if not pc.get("blurb") and not pc.get("intro"):
            pc["blurb"] = "debug grant-all"
            pc["intro"] = "debug grant-all"
        pc.setdefault("games", pc.get("games") or "debug")
        pc.setdefault("activity", pc.get("activity") or "いつでも")
        card_touched = True

    store.save(flush=True)
    summary = {
        "user_id": user_id,
        "monthly": int(user["monthly"]),
        "total": int(user["total"]),
        "wallet": int(user["balance"]),
        "seals_added": len(seals_added),
        "seals_total": len(seal_mod.owned_ids(user)),
        "pets_added": len(pets_added),
        "pets_total": len(pets.owned_ids(user)),
        "arts_added": len(arts_added),
        "arts_total": len(arts.owned_ids(user)),
        "colors_added": len(colors_added),
        "colors_total": len(shop_colors.owned_ids(user)),
        "shoulders_added": len(shoulders_added),
        "shoulders_total": len(shop_shoulders.owned_ids(user)),
        "card_touched": card_touched,
    }
    logger.info("debug grant-all user=%s %s", user_id, summary)
    return summary


def clear_omikuji(store: FanpointStore, user_id: int) -> None:
    """おみくじ当日分を消し、再引き可能にする。"""
    user = store.user(user_id)
    user.pop("omikuji_day", None)
    user.pop("omikuji_pts", None)
    user.pop("omikuji_rank", None)
    user.pop("omikuji_text", None)
    store.save(flush=True)
    logger.info("debug clear-omikuji user=%s", user_id)



def clear_daily(store: FanpointStore, user_id: int) -> None:
    """日次キャップをクリア（翌日付与枠を即使えるようにする）。"""
    user = store.user(user_id)
    user.pop("daily", None)
    store.save(flush=True)
    logger.info("debug clear-daily user=%s", user_id)


def clear_gacha_cooldown(user_id: int) -> None:
    """ペットガチャ冷却を解除（プロセス内メモリ）。"""
    pets.clear_cooldown_for_user(user_id)
    logger.info("debug clear-gacha-cooldown user=%s", user_id)


def clear_art_gacha_cooldown(user_id: int) -> None:
    """絵ガチャ冷却を解除（プロセス内メモリ）。"""
    arts.clear_cooldown_for_user(user_id)
    logger.info("debug clear-art-gacha-cooldown user=%s", user_id)


def clear_question_cooldown(store: FanpointStore, user_id: int) -> None:
    """質問箱の再送クールダウンを解除。"""
    user = store.user(user_id)
    user.pop("question_last_at", None)
    store.save(flush=True)
    logger.info("debug clear-question-cooldown user=%s", user_id)


def clear_question_free(store: FanpointStore, user_id: int) -> None:
    """旧・質問初回無料フラグを消す（現行は毎回課金。CD は触らない）。"""
    user = store.user(user_id)
    user["question_used_free"] = False
    store.save(flush=True)
    logger.info("debug clear-question-free user=%s（legacy）", user_id)


def grant_balance(
    store: FanpointStore,
    user_id: int,
    amount: int,
    *,
    mode: str = "add",
) -> dict[str, Any]:
    """残Ptだけ操作。mode=add は加算、floor は下限まで底上げ。"""
    from fanpoint.points import credit_balance, ensure_balance_field, ensure_month

    user = store.user(user_id)
    ensure_month(user, store=store, user_id=user_id)
    ensure_balance_field(user)
    before = int(user.get("balance") or 0)
    amt = max(0, int(amount))
    if mode == "floor":
        if before < amt:
            user["balance"] = amt
            store.save(flush=True)
        after = int(user.get("balance") or 0)
    else:
        credit_balance(store, user_id, amt, save=True)
        after = int(store.user(user_id).get("balance") or 0)
    summary = {
        "user_id": user_id,
        "mode": mode,
        "before": before,
        "after": after,
        "delta": after - before,
    }
    logger.info("debug grant-balance %s", summary)
    return summary

