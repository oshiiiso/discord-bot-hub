"""肩書きロール（ショップ）の商品定義・所持／装備・期間レンタル。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

import discord

from fanpoint import config as cfg
from fanpoint.points import balance, spend_total
from fanpoint.storage import FanpointStore
from fanpoint.timeutil import format_ymd_hms, now, tz
from logging_config import get_logger

logger = get_logger(__name__)

EquipMode = Literal["perm", "rental"]

_TITLE_USER_KEYS = (
    "titles_owned",
    "title_temps",
    "title_equipped",
    "title_equipped_kind",
    "title_restore_perm",
)


@dataclass(frozen=True)
class ShoulderItem:
    role_id: int
    price: int
    rental_price: int
    label: str


def shoulder_items_from_catalog(rows: list[dict[str, Any]] | None = None) -> tuple[ShoulderItem, ...]:
    from fanpoint import shop_catalog

    raw_rows = (
        rows if rows is not None else shop_catalog.get_catalog().items_by_kind(shop_catalog.KIND_SHOULDER)
    )
    out: list[ShoulderItem] = []
    seen: set[int] = set()
    for row in raw_rows:
        try:
            role_id = int(row.get("role_id"))
        except (TypeError, ValueError):
            continue
        if role_id <= 0 or role_id in seen:
            continue
        pair = shop_catalog.pair_from_row(
            row,
            default_perm=cfg.FANPOINT_SHOULDER_PRICE_DEFAULT,
            default_rental=cfg.FANPOINT_SHOULDER_RENTAL_PRICE_DEFAULT,
        )
        if pair is None:
            continue
        price, rental_price = pair
        label = str(row.get("label") or f"肩書き {role_id}")[:80]
        out.append(
            ShoulderItem(
                role_id=role_id,
                price=price,
                rental_price=rental_price,
                label=label,
            )
        )
        seen.add(role_id)
    return tuple(out)


def shoulder_items() -> tuple[ShoulderItem, ...]:
    return shoulder_items_from_catalog()


def shop_role_ids(items: tuple[ShoulderItem, ...] | None = None) -> frozenset[int]:
    return frozenset(i.role_id for i in (items or shoulder_items()))


def ensure_shoulder_fields(user: dict[str, Any]) -> None:
    if "shoulders_owned" not in user or not isinstance(user.get("shoulders_owned"), list):
        user["shoulders_owned"] = []
    if "shoulder_rentals" not in user or not isinstance(user.get("shoulder_rentals"), dict):
        user["shoulder_rentals"] = {}
    if "shoulder_equipped" not in user:
        user["shoulder_equipped"] = None
    if "shoulder_equipped_mode" not in user:
        user["shoulder_equipped_mode"] = None
    if "shoulder_restore_perm" not in user:
        user["shoulder_restore_perm"] = None


def discard_title_user_data(store: FanpointStore) -> int:
    """旧・表示専用称号のユーザーデータを破棄。変更人数。"""
    users = store.data.get("users") or {}
    n = 0
    for user in users.values():
        if not isinstance(user, dict):
            continue
        changed = False
        for key in _TITLE_USER_KEYS:
            if key in user:
                del user[key]
                changed = True
        if changed:
            n += 1
    if n:
        store.data["titles_discarded"] = True
        store.save()
        logger.info("旧称号ユーザーデータを破棄した: %s 人", n)
    elif not store.data.get("titles_discarded"):
        store.data["titles_discarded"] = True
        store.save()
    return n


def owned_ids(user: dict[str, Any]) -> set[int]:
    ensure_shoulder_fields(user)
    out: set[int] = set()
    for x in user["shoulders_owned"]:
        try:
            out.add(int(x))
        except (TypeError, ValueError):
            continue
    return out


def rental_expires_map(user: dict[str, Any]) -> dict[int, str]:
    ensure_shoulder_fields(user)
    out: dict[int, str] = {}
    for key, val in user["shoulder_rentals"].items():
        try:
            rid = int(key)
        except (TypeError, ValueError):
            continue
        exp = str(val).strip() if val is not None else ""
        if rid > 0 and exp:
            out[rid] = exp
    return out


def _parse_expires(raw: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(raw)
    except (TypeError, ValueError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz())
    return dt.astimezone(tz())


def format_expires_ja(raw: str) -> str:
    dt = _parse_expires(raw)
    if dt is None:
        return raw
    return format_ymd_hms(dt) + "まで"


def equipped_id(user: dict[str, Any]) -> int | None:
    ensure_shoulder_fields(user)
    raw = user.get("shoulder_equipped")
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def equipped_mode(user: dict[str, Any]) -> EquipMode | None:
    ensure_shoulder_fields(user)
    mode = user.get("shoulder_equipped_mode")
    if mode in ("perm", "rental"):
        return mode  # type: ignore[return-value]
    if equipped_id(user) is not None:
        return "perm"
    return None


def equipped(user: dict[str, Any]) -> tuple[int | None, EquipMode | None]:
    return equipped_id(user), equipped_mode(user)


def find_item(role_id: int, items: tuple[ShoulderItem, ...] | None = None) -> ShoulderItem | None:
    for item in items or shoulder_items():
        if item.role_id == role_id:
            return item
    return None


def can_manage_role(guild: discord.Guild, role: discord.Role) -> str | None:
    me = guild.me
    if me is None:
        return "Botメンバーを取得できない"
    if not me.guild_permissions.manage_roles:
        return "ロールの管理権限がない"
    if role >= me.top_role:
        return "対象ロールがBotより上（または同格）"
    if role.is_default() or role.managed:
        return "付与できないロール種別"
    return None


async def place_shoulder_below_colors(guild: discord.Guild, role: discord.Role) -> str | None:
    """肩書きを色ロールより下へ。色が無ければそのまま。失敗理由 or None。"""
    from fanpoint import shop_catalog
    from fanpoint.shop_colors import _catalog_role_positions

    me = guild.me
    if me is None:
        return "Botメンバーを取得できない"
    if role >= me.top_role:
        return "対象ロールがBotより上（または同格）"
    color_pos = _catalog_role_positions(guild, kind=shop_catalog.KIND_COLOR)
    if not color_pos:
        return None
    ceiling = min(color_pos)
    if role.position < ceiling:
        return None
    want = ceiling - 1
    if want < 1:
        return "色ロールより下に肩書きを置けなかった"
    try:
        await role.edit(position=want, reason="囲い隊ポイント: 肩書きを色より下へ")
    except discord.HTTPException as e:
        logger.warning("肩書きロール位置変更に失敗しました role=%s err=%s", role.id, e)
        return "ロール位置の変更に失敗した"
    return None


async def create_shoulder_role(guild: discord.Guild, name: str) -> tuple[discord.Role, str | None] | str:
    """色なし肩書きロールを作成し、可能なら色より下へ。

    成功: (Role, 位置調整の警告 or None)
    失敗: 理由文字列
    """
    me = guild.me
    if me is None:
        return "Botメンバーを取得できない"
    if not me.guild_permissions.manage_roles:
        return "ロールの管理権限がない"
    label = (name or "").strip()[:100]
    if not label:
        return "表示名が空"
    try:
        role = await guild.create_role(
            name=label,
            colour=discord.Colour.default(),
            hoist=True,
            reason="囲い隊ポイント: 肩書きロール作成",
        )
    except discord.HTTPException as e:
        logger.warning("肩書きロール作成に失敗しました guild=%s err=%s", guild.id, e)
        return "ロールの作成に失敗した"
    pos_err = await place_shoulder_below_colors(guild, role)
    if pos_err:
        logger.warning("肩書きは作れたが位置調整失敗 role=%s detail=%s", role.id, pos_err)
    return role, pos_err


async def sync_member_roles(
    member: discord.Member,
    *,
    equip_role_id: int | None,
    shop_ids: frozenset[int],
) -> str | None:
    guild = member.guild
    to_remove = [r for r in member.roles if r.id in shop_ids]
    to_add: discord.Role | None = None
    if equip_role_id is not None:
        role = guild.get_role(equip_role_id)
        if role is None:
            return "肩書きロールが見つからない"
        reason = can_manage_role(guild, role)
        if reason:
            return reason
        to_add = role
    for role in to_remove:
        if can_manage_role(guild, role):
            return can_manage_role(guild, role)
    try:
        if to_remove:
            await member.remove_roles(*to_remove, reason="囲い隊ポイント: 肩書きの付け替え")
        if to_add is not None and to_add not in member.roles:
            await member.add_roles(to_add, reason="囲い隊ポイント: 肩書きの装備")
    except discord.HTTPException as e:
        logger.warning("肩書きロール付け替えに失敗しました user=%s err=%s", member.id, e)
        return "ロールの付け替えに失敗した"
    return None


def purge_expired(store: FanpointStore, user_id: int, *, save: bool = True) -> bool:
    user = store.user(user_id)
    ensure_shoulder_fields(user)
    rentals = rental_expires_map(user)
    if not rentals:
        return False
    n = now()
    changed = False
    kept: dict[str, str] = {}
    expired_ids: list[int] = []
    for rid, exp_raw in rentals.items():
        exp = _parse_expires(exp_raw)
        if exp is None or n >= exp:
            expired_ids.append(rid)
            changed = True
        else:
            kept[str(rid)] = exp_raw
    if not changed:
        return False
    user["shoulder_rentals"] = kept
    eid, mode = equipped(user)
    if mode == "rental" and eid in expired_ids:
        user["shoulder_equipped"] = None
        user["shoulder_equipped_mode"] = None
        restore = user.get("shoulder_restore_perm")
        try:
            restore_id = int(restore) if restore not in (None, "") else None
        except (TypeError, ValueError):
            restore_id = None
        if restore_id is not None and restore_id in owned_ids(user):
            user["shoulder_equipped"] = restore_id
            user["shoulder_equipped_mode"] = "perm"
        user["shoulder_restore_perm"] = None
        logger.info(
            "期間肩書き満了 user=%s expired=%s restore=%s",
            user_id,
            expired_ids,
            user.get("shoulder_equipped"),
        )
    else:
        logger.info("期間肩書き満了（非装備） user=%s expired=%s", user_id, expired_ids)
    if save:
        store.save()
    return True


def purge_all_expired(store: FanpointStore) -> list[int]:
    users = store.data.get("users") or {}
    changed: list[int] = []
    for key in list(users.keys()):
        try:
            uid = int(key)
        except (TypeError, ValueError):
            continue
        if purge_expired(store, uid, save=False):
            changed.append(uid)
    if changed:
        store.save()
    return changed


def purchase_or_equip(
    store: FanpointStore,
    user_id: int,
    role_id: int,
    *,
    mode: EquipMode,
    items: tuple[ShoulderItem, ...] | None = None,
    extend: bool = False,
) -> tuple[str, int]:
    purge_expired(store, user_id, save=True)
    catalog = items or shoulder_items()
    item = find_item(role_id, catalog)
    if item is None:
        return "not_found", 0
    user = store.user(user_id)
    ensure_shoulder_fields(user)
    if mode == "perm":
        if role_id in owned_ids(user):
            return "ok_equip", 0
        price = item.price
    else:
        if role_id in owned_ids(user):
            return "blocked_perm", 0
        if role_id in rental_expires_map(user) and not extend:
            return "ok_equip", 0
        price = item.rental_price
    _, total = balance(store, user_id)
    if total < price:
        return "insufficient", price
    return "ok_purchase", price


def _rental_expiry_after_purchase(user: dict[str, Any], role_id: int) -> str:
    base = now()
    existing = rental_expires_map(user).get(role_id)
    if existing:
        exp = _parse_expires(existing)
        if exp is not None and exp > base:
            base = exp
    return (base + timedelta(seconds=cfg.FANPOINT_RENTAL_SECONDS)).isoformat()


def commit_own_and_equip(
    store: FanpointStore,
    user_id: int,
    role_id: int,
    *,
    mode: EquipMode,
    spent: int,
) -> None:
    user = store.user(user_id)
    ensure_shoulder_fields(user)
    eid, emode = equipped(user)

    if mode == "perm":
        owned = owned_ids(user)
        owned.add(role_id)
        user["shoulders_owned"] = sorted(owned)
        if emode == "rental":
            user["shoulder_restore_perm"] = role_id
        user["shoulder_equipped"] = role_id
        user["shoulder_equipped_mode"] = "perm"
        if emode != "rental":
            user["shoulder_restore_perm"] = None
    else:
        rentals = {str(k): v for k, v in rental_expires_map(user).items()}
        if spent > 0:
            rentals[str(role_id)] = _rental_expiry_after_purchase(user, role_id)
        elif str(role_id) not in rentals:
            rentals[str(role_id)] = _rental_expiry_after_purchase(user, role_id)
        user["shoulder_rentals"] = rentals
        if emode == "perm" and eid is not None:
            user["shoulder_restore_perm"] = eid
        elif emode == "rental":
            pass
        elif not user.get("shoulder_restore_perm"):
            user["shoulder_restore_perm"] = None
        user["shoulder_equipped"] = role_id
        user["shoulder_equipped_mode"] = "rental"

    if spent > 0:
        if not spend_total(store, user_id, spent):
            raise RuntimeError("spend_total failed after shoulder grant")
    else:
        store.save()
    logger.info(
        "肩書き装備 user=%s role=%s mode=%s spent=%s",
        user_id,
        role_id,
        mode,
        spent,
    )


def commit_unequip(store: FanpointStore, user_id: int) -> None:
    user = store.user(user_id)
    ensure_shoulder_fields(user)
    user["shoulder_equipped"] = None
    user["shoulder_equipped_mode"] = None
    user["shoulder_restore_perm"] = None
    store.save()
    logger.info("肩書き解除 user=%s", user_id)
