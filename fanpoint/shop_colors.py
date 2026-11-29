"""名前の色（ショップ色ロール）の商品定義・所持／装備・期間レンタル。"""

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


@dataclass(frozen=True)
class ColorItem:
    role_id: int
    price: int
    rental_price: int
    label: str
    emoji: str | None = None


def parse_color_items(raw: str) -> tuple[ColorItem, ...]:
    """旧形式 roleId:price:表示名|絵文字 のパース（移行・テスト用）。"""
    if not str(raw).strip():
        return ()
    out: list[ColorItem] = []
    for part in str(raw).split(","):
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
            price = int(bits[1].strip()) if bits[1].strip() else cfg.FANPOINT_COLOR_PRICE_DEFAULT
        except ValueError:
            continue
        label = bits[2].strip() if len(bits) >= 3 and bits[2].strip() else f"色 {role_id}"
        if role_id <= 0 or price < 0:
            continue
        from fanpoint.shop_catalog import resolve_perm_rental_prices

        perm, rental = resolve_perm_rental_prices(
            price=price,
            rental_price=None,
            default_perm=cfg.FANPOINT_COLOR_PRICE_DEFAULT,
            default_rental=cfg.FANPOINT_COLOR_RENTAL_PRICE_DEFAULT,
        )
        out.append(
            ColorItem(
                role_id=role_id,
                price=perm,
                rental_price=rental,
                label=label[:80],
                emoji=emoji,
            )
        )
    seen: set[int] = set()
    uniq: list[ColorItem] = []
    for item in out:
        if item.role_id in seen:
            continue
        seen.add(item.role_id)
        uniq.append(item)
    return tuple(uniq)


def select_emoji(item: ColorItem) -> str | discord.PartialEmoji | None:
    if not item.emoji:
        return None
    raw = item.emoji.strip()
    if raw.startswith("<") and raw.endswith(">"):
        try:
            return discord.PartialEmoji.from_str(raw)
        except Exception:
            return None
    return raw


def color_items_from_catalog(rows: list[dict[str, Any]] | None = None) -> tuple[ColorItem, ...]:
    from fanpoint import shop_catalog

    raw_rows = rows if rows is not None else shop_catalog.get_catalog().items_by_kind(shop_catalog.KIND_COLOR)
    out: list[ColorItem] = []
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
            default_perm=cfg.FANPOINT_COLOR_PRICE_DEFAULT,
            default_rental=cfg.FANPOINT_COLOR_RENTAL_PRICE_DEFAULT,
        )
        if pair is None:
            continue
        price, rental_price = pair
        label = str(row.get("label") or f"色 {role_id}")[:80]
        emoji = row.get("emoji")
        emoji_s = str(emoji).strip() if emoji else None
        out.append(
            ColorItem(
                role_id=role_id,
                price=price,
                rental_price=rental_price,
                label=label,
                emoji=emoji_s or None,
            )
        )
        seen.add(role_id)
    return tuple(out)


def color_items() -> tuple[ColorItem, ...]:
    return color_items_from_catalog()


def shop_role_ids(items: tuple[ColorItem, ...] | None = None) -> frozenset[int]:
    return frozenset(i.role_id for i in (items or color_items()))


def ensure_color_fields(user: dict[str, Any]) -> None:
    if "colors_owned" not in user or not isinstance(user.get("colors_owned"), list):
        user["colors_owned"] = []
    if "color_rentals" not in user or not isinstance(user.get("color_rentals"), dict):
        user["color_rentals"] = {}
    if "color_equipped" not in user:
        user["color_equipped"] = None
    if "color_equipped_mode" not in user:
        user["color_equipped_mode"] = None
    if "color_restore_perm" not in user:
        user["color_restore_perm"] = None


def owned_ids(user: dict[str, Any]) -> set[int]:
    ensure_color_fields(user)
    out: set[int] = set()
    for x in user["colors_owned"]:
        try:
            out.add(int(x))
        except (TypeError, ValueError):
            continue
    return out


def rental_expires_map(user: dict[str, Any]) -> dict[int, str]:
    ensure_color_fields(user)
    out: dict[int, str] = {}
    for key, val in user["color_rentals"].items():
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
    ensure_color_fields(user)
    raw = user.get("color_equipped")
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def equipped_mode(user: dict[str, Any]) -> EquipMode | None:
    ensure_color_fields(user)
    mode = user.get("color_equipped_mode")
    if mode in ("perm", "rental"):
        return mode  # type: ignore[return-value]
    # 旧データ互換: 装備だけある場合は常設扱い
    if equipped_id(user) is not None:
        return "perm"
    return None


def equipped(user: dict[str, Any]) -> tuple[int | None, EquipMode | None]:
    return equipped_id(user), equipped_mode(user)


def find_item(role_id: int, items: tuple[ColorItem, ...] | None = None) -> ColorItem | None:
    for item in items or color_items():
        if item.role_id == role_id:
            return item
    return None


def can_manage_color(guild: discord.Guild, role: discord.Role) -> str | None:
    """付与可能なら None。不可なら短い理由。"""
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


def parse_hex_color(raw: str) -> discord.Colour | str:
    """#RGB / #RRGGBB / RGB / RRGGBB。成功時 Colour、失敗時理由。"""
    s = (raw or "").strip().lstrip("#")
    if len(s) == 3 and all(c in "0123456789abcdefABCDEF" for c in s):
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6 or any(c not in "0123456789abcdefABCDEF" for c in s):
        return "カラーコードは #RRGGBB（または #RGB）で指定してね"
    try:
        return discord.Colour(int(s, 16))
    except ValueError:
        return "カラーコードが不正"


def _catalog_role_positions(guild: discord.Guild, *, kind: str) -> list[int]:
    from fanpoint import shop_catalog

    positions: list[int] = []
    for row in shop_catalog.get_catalog().items_by_kind(kind):
        try:
            rid = int(row.get("role_id"))
        except (TypeError, ValueError):
            continue
        role = guild.get_role(rid)
        if role is not None:
            positions.append(role.position)
    return positions


async def place_color_above_shoulders(guild: discord.Guild, role: discord.Role) -> str | None:
    """色ロールを肩書きの直上へ。失敗理由 or None。

    既存色の最上段を狙うと、色とおしーそBotのあいだにある他Botの
    managed ロールにぶつかって位置変更が失敗しやすい。肩書き直上なら足りる。
    """
    from fanpoint import shop_catalog

    me = guild.me
    if me is None:
        return "Botメンバーを取得できない"
    if role >= me.top_role:
        return "対象ロールがBotより上（または同格）"
    if role.is_default() or role.managed:
        return "付与できないロール種別"
    shoulder_pos = _catalog_role_positions(guild, kind=shop_catalog.KIND_SHOULDER)
    if not shoulder_pos:
        return None
    floor = max(shoulder_pos)
    if role.position > floor:
        return None
    want = floor + 1
    if want >= me.top_role.position:
        return "Botより上に色ロールを置けない（おしーそBotロールを上げて）"
    try:
        await role.edit(position=want, reason="囲い隊ポイント: 色ロールを肩書きより上へ")
    except discord.HTTPException as e:
        logger.warning("色ロール位置変更に失敗しました role=%s err=%s", role.id, e)
        return "ロール位置の変更に失敗した"
    return None


async def repair_colors_above_shoulders(guild: discord.Guild) -> list[str]:
    """カタログ上の色で肩書き以下にいるものを直上へ。警告文言のリスト。"""
    from fanpoint import shop_catalog

    warns: list[str] = []
    for row in shop_catalog.get_catalog().items_by_kind(shop_catalog.KIND_COLOR):
        try:
            rid = int(row.get("role_id"))
        except (TypeError, ValueError):
            continue
        role = guild.get_role(rid)
        if role is None:
            continue
        detail = await place_color_above_shoulders(guild, role)
        if detail:
            label = (row.get("label") or role.name or str(rid))[:40]
            warns.append(f"{label}: {detail}")
    return warns


async def create_color_role(
    guild: discord.Guild,
    name: str,
    colour: discord.Colour,
) -> tuple[discord.Role, str | None] | str:
    """色ロールを作成し、可能なら肩書きより上へ。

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
            colour=colour,
            reason="囲い隊ポイント: 色ロール作成",
        )
    except discord.HTTPException as e:
        logger.warning("色ロール作成に失敗しました guild=%s err=%s", guild.id, e)
        return "ロールの作成に失敗した"
    pos_err = await place_color_above_shoulders(guild, role)
    if pos_err:
        logger.warning("色ロールは作れたが位置調整失敗 role=%s detail=%s", role.id, pos_err)
    return role, pos_err


async def sync_member_roles(
    member: discord.Member,
    *,
    equip_role_id: int | None,
    shop_ids: frozenset[int],
) -> str | None:
    """ショップ色ロールを付け替え。失敗理由 or None。"""
    guild = member.guild
    to_remove = [r for r in member.roles if r.id in shop_ids]
    to_add: discord.Role | None = None
    if equip_role_id is not None:
        role = guild.get_role(equip_role_id)
        if role is None:
            return "色ロールが見つからない"
        reason = can_manage_color(guild, role)
        if reason:
            return reason
        to_add = role
    for role in to_remove:
        if can_manage_color(guild, role):
            return can_manage_color(guild, role)
    try:
        if to_remove:
            await member.remove_roles(*to_remove, reason="囲い隊ポイント: 色の付け替え")
        if to_add is not None and to_add not in member.roles:
            await member.add_roles(to_add, reason="囲い隊ポイント: 色の装備")
    except discord.HTTPException as e:
        logger.warning("色ロール付け替えに失敗しました user=%s err=%s", member.id, e)
        return "ロールの付け替えに失敗した"
    return None


def purge_expired(store: FanpointStore, user_id: int, *, save: bool = True) -> bool:
    """満了した期間色を削除。変更があれば True。"""
    user = store.user(user_id)
    ensure_color_fields(user)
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
    user["color_rentals"] = kept
    eid, mode = equipped(user)
    if mode == "rental" and eid in expired_ids:
        user["color_equipped"] = None
        user["color_equipped_mode"] = None
        restore = user.get("color_restore_perm")
        try:
            restore_id = int(restore) if restore not in (None, "") else None
        except (TypeError, ValueError):
            restore_id = None
        if restore_id is not None and restore_id in owned_ids(user):
            user["color_equipped"] = restore_id
            user["color_equipped_mode"] = "perm"
        user["color_restore_perm"] = None
        logger.info(
            "期間色満了 user=%s expired=%s restore=%s",
            user_id,
            expired_ids,
            user.get("color_equipped"),
        )
    else:
        logger.info("期間色満了（非装備） user=%s expired=%s", user_id, expired_ids)
    if save:
        store.save()
    return True


def purge_all_expired(store: FanpointStore) -> list[int]:
    """全ユーザーの満了処理。変更した user_id 一覧。"""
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
    items: tuple[ColorItem, ...] | None = None,
    extend: bool = False,
) -> tuple[str, int]:
    """戻り値: (status, price_or_0)。

    status: ok_purchase / ok_equip / not_found / insufficient
    extend=True のとき、1週間所持中でも有料で期限延長する。
    """
    purge_expired(store, user_id, save=True)
    catalog = items or color_items()
    item = find_item(role_id, catalog)
    if item is None:
        return "not_found", 0
    user = store.user(user_id)
    ensure_color_fields(user)
    if mode == "perm":
        if role_id in owned_ids(user):
            return "ok_equip", 0
        price = item.price
    else:
        # 常設所持中は1週間不要（購入・付け替え・延長いずれも不可）
        if role_id in owned_ids(user):
            return "blocked_perm", 0
        # 所持中の付け替えは無料。延長購入は extend=True
        if role_id in rental_expires_map(user) and not extend:
            return "ok_equip", 0
        price = item.rental_price
    _, total = balance(store, user_id)
    if total < price:
        return "insufficient", price
    return "ok_purchase", price


def _rental_expiry_after_purchase(user: dict[str, Any], role_id: int) -> str:
    """購入／延長後の満了時刻。残っていればその先から +1期間。"""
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
    ensure_color_fields(user)
    eid, emode = equipped(user)

    if mode == "perm":
        owned = owned_ids(user)
        owned.add(role_id)
        user["colors_owned"] = sorted(owned)
        if emode == "rental":
            user["color_restore_perm"] = role_id
        user["color_equipped"] = role_id
        user["color_equipped_mode"] = "perm"
        if emode != "rental":
            user["color_restore_perm"] = None
    else:
        rentals = {str(k): v for k, v in rental_expires_map(user).items()}
        if spent > 0:
            rentals[str(role_id)] = _rental_expiry_after_purchase(user, role_id)
        elif str(role_id) not in rentals:
            rentals[str(role_id)] = _rental_expiry_after_purchase(user, role_id)
        user["color_rentals"] = rentals
        if emode == "perm" and eid is not None:
            user["color_restore_perm"] = eid
        elif emode == "rental":
            pass
        elif not user.get("color_restore_perm"):
            user["color_restore_perm"] = None
        user["color_equipped"] = role_id
        user["color_equipped_mode"] = "rental"

    if spent > 0:
        if not spend_total(store, user_id, spent):
            raise RuntimeError("spend_total failed after color grant")
    else:
        store.save()
    logger.info(
        "色装備 user=%s role=%s mode=%s spent=%s",
        user_id,
        role_id,
        mode,
        spent,
    )


def commit_unequip(store: FanpointStore, user_id: int) -> None:
    user = store.user(user_id)
    ensure_color_fields(user)
    user["color_equipped"] = None
    user["color_equipped_mode"] = None
    user["color_restore_perm"] = None
    store.save()
    logger.info("色解除 user=%s", user_id)


def migrate_member(store: FanpointStore, member: discord.Member, shop_ids: frozenset[int]) -> bool:
    """既存色ロール所持を取り込み。変更があれば True。"""
    if not shop_ids:
        return False
    on_member = [r for r in member.roles if r.id in shop_ids]
    if not on_member:
        return False
    on_member.sort(key=lambda r: r.position, reverse=True)
    user = store.user(member.id)
    ensure_color_fields(user)
    owned = owned_ids(user)
    before_owned = set(owned)
    before_eq = equipped_id(user)
    for role in on_member:
        owned.add(role.id)
    user["colors_owned"] = sorted(owned)
    if equipped_id(user) not in owned:
        user["color_equipped"] = on_member[0].id
        user["color_equipped_mode"] = "perm"
    return before_owned != owned or before_eq != equipped_id(user)


def run_migration(store: FanpointStore, guild: discord.Guild) -> int:
    """ギルド全メンバーをスキャン。取り込んだ人数。"""
    items = color_items()
    ids = shop_role_ids(items)
    if not ids:
        return 0
    count = 0
    for member in guild.members:
        if member.bot:
            continue
        if migrate_member(store, member, ids):
            count += 1
    store.data["color_migrated"] = True
    store.save()
    logger.info("色ロールマイグレーション完了 guild=%s members=%s", guild.id, count)
    return count
