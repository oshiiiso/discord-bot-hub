"""管理用リセット（Pt／所持を scope で分割）。"""

from __future__ import annotations

from typing import Any, Literal

import discord

from fanpoint import arts
from fanpoint import pets
from fanpoint import profile_card as card
from fanpoint import seals as seal_mod
from fanpoint import shop_colors
from fanpoint import shop_shoulders
from fanpoint.storage import FanpointStore
from fanpoint.timeutil import month_key
from logging_config import get_logger

logger = get_logger(__name__)

ResetScope = Literal[
    "monthly_pts",
    "total_pts",
    "pts",
    "pets",
    "arts",
    "seals",
    "card",
    "collections",
    "colors",
    "shoulders",
    "shop_roles",
    "all",
]

RESET_SCOPES: tuple[ResetScope, ...] = (
    "monthly_pts",
    "total_pts",
    "pts",
    "pets",
    "arts",
    "seals",
    "card",
    "collections",
    "colors",
    "shoulders",
    "shop_roles",
    "all",
)


def _empty_summary(user_id: int, scope: ResetScope) -> dict[str, Any]:
    return {
        "user_id": user_id,
        "scope": scope,
        "monthly_cleared": False,
        "total_cleared": False,
        "pets_cleared": False,
        "arts_cleared": False,
        "seals_cleared": False,
        "card_cleared": False,
        "colors_cleared": False,
        "shoulders_cleared": False,
        "omikuji_cleared": False,
        "daily_cleared": False,
        "gacha_cd_cleared": False,
        "question_cd_cleared": False,
        "strip_colors": False,
        "strip_shoulders": False,
    }


def _clear_monthly(user: dict[str, Any]) -> None:
    user["monthly"] = 0
    user["monthly_month"] = month_key()


def _clear_total_pts(user: dict[str, Any]) -> None:
    user["total"] = 0
    user["balance"] = 0


def _clear_pets(user: dict[str, Any]) -> None:
    pets.ensure_pet_fields(user)
    user["pets_owned"] = []


def _clear_arts(user: dict[str, Any]) -> None:
    arts.ensure_art_fields(user)
    user["arts_owned"] = []


def _clear_card(user: dict[str, Any]) -> None:
    user["profile_card"] = {
        "created": False,
        "intro": "",
        "games": "",
        "activity": "",
        "blurb": "",
        "bg_id": card.BG_NONE,
        "frame_id": card.FRAME_NONE,
        "seal_ids": [],
        "shoulder_ids": [],
    }


def _clear_seals(user: dict[str, Any]) -> None:
    seal_mod.ensure_user_seals(user)
    user["seals_owned"] = []
    pc = user.get("profile_card")
    if isinstance(pc, dict):
        pc["seal_ids"] = []


def _clear_colors(user: dict[str, Any]) -> None:
    shop_colors.ensure_color_fields(user)
    user["colors_owned"] = []
    user["color_rentals"] = {}
    user["color_equipped"] = None
    user["color_equipped_mode"] = None
    user["color_restore_perm"] = None


def _clear_shoulders(user: dict[str, Any]) -> None:
    shop_shoulders.ensure_shoulder_fields(user)
    user["shoulders_owned"] = []
    user["shoulder_rentals"] = {}
    user["shoulder_equipped"] = None
    user["shoulder_equipped_mode"] = None
    user["shoulder_restore_perm"] = None
    pc = user.get("profile_card")
    if isinstance(pc, dict):
        pc["shoulder_ids"] = []


def _clear_omikuji(user: dict[str, Any]) -> None:
    user.pop("omikuji_day", None)
    user.pop("omikuji_pts", None)
    user.pop("omikuji_rank", None)
    user.pop("omikuji_text", None)


def _clear_daily(user: dict[str, Any]) -> None:
    user.pop("daily", None)


def _clear_gacha_cooldowns(user_id: int) -> None:
    pets.clear_cooldown_for_user(user_id)
    arts.clear_cooldown_for_user(user_id)


def _clear_question_cooldown(user: dict[str, Any]) -> None:
    user.pop("question_last_at", None)


def _flags_for_scope(scope: ResetScope) -> dict[str, bool]:
    """どのクリア処理を走らせるか。"""
    f = {
        "monthly": False,
        "total": False,
        "pets": False,
        "arts": False,
        "seals": False,
        "card": False,
        "colors": False,
        "shoulders": False,
        "omikuji": False,
        "daily": False,
        "gacha_cd": False,
        "question_cd": False,
    }
    if scope == "monthly_pts":
        f["monthly"] = True
    elif scope == "total_pts":
        f["total"] = True
    elif scope == "pts":
        f["monthly"] = True
        f["total"] = True
    elif scope == "pets":
        f["pets"] = True
    elif scope == "arts":
        f["arts"] = True
    elif scope == "seals":
        f["seals"] = True
    elif scope == "card":
        f["card"] = True
    elif scope == "collections":
        f["pets"] = True
        f["arts"] = True
        f["seals"] = True
        f["card"] = True
    elif scope == "colors":
        f["colors"] = True
    elif scope == "shoulders":
        f["shoulders"] = True
    elif scope == "shop_roles":
        f["colors"] = True
        f["shoulders"] = True
    elif scope == "all":
        for key in f:
            f[key] = True
    return f


async def _strip_shop_roles(
    member: discord.Member,
    *,
    colors: bool,
    shoulders: bool,
) -> list[str]:
    """ショップ管理下の色・肩書きロールを外す。失敗理由の短い一覧。"""
    warns: list[str] = []
    to_remove: list[discord.Role] = []
    color_ids = shop_colors.shop_role_ids() if colors else set()
    shoulder_ids = shop_shoulders.shop_role_ids() if shoulders else set()
    for role in member.roles:
        if role.id in color_ids or role.id in shoulder_ids:
            to_remove.append(role)
    if not to_remove:
        return warns
    try:
        await member.remove_roles(*to_remove, reason="fanpoint reset shop roles")
    except discord.Forbidden:
        warns.append("ロール解除権限不足")
    except discord.HTTPException as exc:
        warns.append(f"ロール解除失敗:{exc.code}")
        logger.warning("reset ロール解除失敗 user=%s", member.id, exc_info=True)
    return warns


def reset_one(
    store: FanpointStore,
    user_id: int,
    *,
    scope: ResetScope,
    save: bool = True,
) -> dict[str, Any]:
    """1ユーザーをリセット。戻り値は変更サマリ。"""
    user = store.user(user_id)
    flags = _flags_for_scope(scope)
    summary = _empty_summary(user_id, scope)

    if flags["monthly"]:
        _clear_monthly(user)
        summary["monthly_cleared"] = True
    if flags["total"]:
        _clear_total_pts(user)
        summary["total_cleared"] = True
    if flags["pets"]:
        _clear_pets(user)
        summary["pets_cleared"] = True
    if flags["arts"]:
        _clear_arts(user)
        summary["arts_cleared"] = True
    if flags["seals"]:
        _clear_seals(user)
        summary["seals_cleared"] = True
    if flags["card"]:
        _clear_card(user)
        summary["card_cleared"] = True
    if flags["colors"]:
        _clear_colors(user)
        summary["colors_cleared"] = True
        summary["strip_colors"] = True
    if flags["shoulders"]:
        _clear_shoulders(user)
        summary["shoulders_cleared"] = True
        summary["strip_shoulders"] = True
    if flags["omikuji"]:
        _clear_omikuji(user)
        summary["omikuji_cleared"] = True
    if flags["daily"]:
        _clear_daily(user)
        summary["daily_cleared"] = True
    if flags["gacha_cd"]:
        _clear_gacha_cooldowns(user_id)
        summary["gacha_cd_cleared"] = True
    if flags["question_cd"]:
        _clear_question_cooldown(user)
        summary["question_cd_cleared"] = True

    if save:
        store.save(flush=True)
    logger.info("ポイントリセット user=%s scope=%s", user_id, scope)
    return summary


def reset_all(
    store: FanpointStore,
    *,
    scope: ResetScope,
) -> dict[str, Any]:
    """全ユーザーをリセット。"""
    users = store.data.get("users") or {}
    ids: list[int] = []
    for key in list(users.keys()):
        try:
            uid = int(key)
        except (TypeError, ValueError):
            continue
        reset_one(store, uid, scope=scope, save=False)
        ids.append(uid)
    store.save(flush=True)
    flags = _flags_for_scope(scope)
    return {
        "users": len(ids),
        "user_ids": ids,
        "scope": scope,
        "strip_colors": flags["colors"],
        "strip_shoulders": flags["shoulders"],
    }



async def apply_role_strip(
    guild: discord.Guild | None,
    user_ids: list[int],
    *,
    colors: bool,
    shoulders: bool,
) -> int:
    """Discord 上の色・肩書きロールを外す。失敗人数を返す。"""
    if guild is None or (not colors and not shoulders):
        return 0
    fails = 0
    for uid in user_ids:
        member = guild.get_member(uid)
        if member is None:
            try:
                member = await guild.fetch_member(uid)
            except (discord.NotFound, discord.HTTPException):
                continue
        warns = await _strip_shop_roles(member, colors=colors, shoulders=shoulders)
        if warns:
            fails += 1
    return fails
