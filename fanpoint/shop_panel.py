"""ショップパネル／色・肩書き画面の表示生成。"""

from __future__ import annotations

import discord

from fanpoint import config as cfg
from fanpoint import messages as msg
from fanpoint import shop_colors
from fanpoint import shop_shoulders
from fanpoint.points import balance
from fanpoint.storage import FanpointStore


def build_shop_header() -> str:
    """交換所パネル先頭文言（LayoutView の TextDisplay 用）。"""
    return msg.MSG_SHOP_HEADER


def build_exchange_section() -> str:
    return msg.MSG_SHOP_SECTION_EXCHANGE


def build_gacha_section() -> str:
    return msg.MSG_SHOP_SECTION_PET.format(
        pet_cost=int(cfg.FANPOINT_PET_COST),
        art_cost=int(cfg.FANPOINT_ART_COST),
        accept=int(cfg.FANPOINT_ART_ACCEPT_POINTS),
        accept_day=int(cfg.FANPOINT_ART_ACCEPT_DAY_MAX),
    )


def build_goods_section() -> str:
    return msg.MSG_SHOP_SECTION_GOODS


def build_card_section() -> str:
    return msg.MSG_SHOP_SECTION_CARD.format(regen=int(cfg.FANPOINT_CARD_REGEN_PRICE))


def gacha_title_block(label: str, *, has_title: bool, titled: str, id_only: str) -> str:
    """タイトルありは見出し強調、なしは #ID を太字。"""
    body = " ".join(str(label or "").split())
    if not body:
        body = "#?"
    if has_title:
        return titled.format(label=body)
    return id_only.format(label=body)


def _album_title_line(label: str, *, has_title: bool) -> str:
    body = " ".join(str(label or "").split()) or "#?"
    if has_title:
        return f"**{body}**"
    return f"`{body}`"


def _obtained_display(raw: str) -> str:
    text = (raw or "").strip()
    if text.endswith("取得"):
        text = text[: -len("取得")].strip()
    return text or "不明"


def format_pet_album_details(items: list) -> str:
    """pets album_grid の items から所持一覧本文を作る。"""
    from fanpoint import pets

    blocks: list[str] = []
    for i, (entry, row) in enumerate(items, start=1):
        has_title = bool((entry.display_name or "").strip())
        line = msg.MSG_PET_ALBUM_ITEM.format(
            n=i,
            title_line=_album_title_line(entry.label(), has_title=has_title),
            obtained=_obtained_display(
                pets.format_obtained_ja(str(row.get("obtained_at") or ""))
            ),
        )
        if entry.state == pets.STATE_SAVE_UNTIL and entry.save_until:
            until = pets.format_save_until_ja(entry.save_until)
            if pets.save_until_urgent(entry.save_until):
                line += msg.MSG_PET_ALBUM_ITEM_SAVE_URGENT.format(until=until)
            else:
                line += msg.MSG_PET_ALBUM_ITEM_SAVE.format(until=until)
        blocks.append(line)
    return "\n\n".join(blocks)


async def format_art_album_details(
    items: list,
    *,
    guild: discord.Guild | None,
    author_name,
) -> str:
    """arts album_grid の items から所持一覧本文を作る。author_name(guild, id)->str。"""
    from fanpoint import arts

    blocks: list[str] = []
    for i, (entry, row) in enumerate(items, start=1):
        has_title = bool((entry.display_name or "").strip())
        if arts.is_anonymous(entry):
            author = msg.MSG_ART_AUTHOR_ANON
        else:
            author = await author_name(guild, entry.author_id)
        line = msg.MSG_ART_ALBUM_ITEM.format(
            n=i,
            title_line=_album_title_line(entry.label(), has_title=has_title),
            author=author,
            obtained=_obtained_display(
                arts.format_obtained_ja(str(row.get("obtained_at") or ""))
            ),
        )
        if entry.state == arts.STATE_SAVE_UNTIL and entry.save_until:
            until = arts.format_save_until_ja(entry.save_until)
            if arts.save_until_urgent(entry.save_until):
                line += msg.MSG_ART_ALBUM_ITEM_SAVE_URGENT.format(until=until)
            else:
                line += msg.MSG_ART_ALBUM_ITEM_SAVE.format(until=until)
        blocks.append(line)
    return "\n\n".join(blocks)


def build_balance_text(store: FanpointStore, user_id: int) -> str:
    from fanpoint.points import balances

    monthly, total, wallet = balances(store, user_id)
    return msg.MSG_BALANCE.format(monthly=monthly, total=total, wallet=wallet)


def build_color_embed(
    store: FanpointStore,
    user_id: int,
    *,
    guild: discord.Guild | None = None,
    preview_role_id: int | None = None,
) -> discord.Embed:
    """説明＋累計。プレビュー中は左の色帯＝ロールの実色。"""
    shop_colors.purge_expired(store, user_id, save=True)
    _, total = balance(store, user_id)
    desc = msg.MSG_COLOR_DESC.format(total=total)
    color = msg.MSG_COLOR_EMBED_COLOR
    item = shop_colors.find_item(preview_role_id) if preview_role_id else None
    if item is not None:
        role = guild.get_role(item.role_id) if guild else None
        if role is not None and role.color.value:
            color = role.color.value
        user = store.user(user_id)
        owned = shop_colors.owned_ids(user)
        rentals = shop_colors.rental_expires_map(user)
        tips: list[str] = []
        if item.role_id in owned:
            tips.append(msg.MSG_COLOR_PREVIEW_OWNED_PERM.format(label=item.label))
            tips.append(msg.MSG_COLOR_PREVIEW_RENTAL_BLOCKED)
        else:
            tips.append(
                msg.MSG_COLOR_PREVIEW_BUY_PERM.format(label=item.label, price=item.price)
            )
            if item.role_id in rentals:
                tips.append(
                    msg.MSG_COLOR_PREVIEW_OWNED_RENTAL.format(
                        label=item.label,
                        when=shop_colors.format_expires_ja(rentals[item.role_id]),
                    )
                )
            else:
                tips.append(
                    msg.MSG_COLOR_PREVIEW_BUY_RENTAL.format(
                        label=item.label, price=item.rental_price
                    )
                )
        desc = f"{desc}\n\n" + "\n".join(tips)
    return discord.Embed(
        title=msg.MSG_COLOR_TITLE,
        description=desc,
        color=color,
    )


def build_shoulder_embed(
    store: FanpointStore,
    user_id: int,
    *,
    preview_role_id: int | None = None,
) -> discord.Embed:
    shop_shoulders.purge_expired(store, user_id, save=True)
    _, total = balance(store, user_id)
    desc = msg.MSG_SHOULDER_DESC.format(total=total)
    item = shop_shoulders.find_item(preview_role_id) if preview_role_id else None
    if item is not None:
        user = store.user(user_id)
        owned = shop_shoulders.owned_ids(user)
        rentals = shop_shoulders.rental_expires_map(user)
        tips: list[str] = []
        if item.role_id in owned:
            tips.append(msg.MSG_SHOULDER_PREVIEW_OWNED_PERM.format(label=item.label))
            tips.append(msg.MSG_SHOULDER_PREVIEW_RENTAL_BLOCKED)
        else:
            tips.append(
                msg.MSG_SHOULDER_PREVIEW_BUY_PERM.format(label=item.label, price=item.price)
            )
            if item.role_id in rentals:
                tips.append(
                    msg.MSG_SHOULDER_PREVIEW_OWNED_RENTAL.format(
                        label=item.label,
                        when=shop_shoulders.format_expires_ja(rentals[item.role_id]),
                    )
                )
            else:
                tips.append(
                    msg.MSG_SHOULDER_PREVIEW_BUY_RENTAL.format(
                        label=item.label, price=item.rental_price
                    )
                )
        desc = f"{desc}\n\n" + "\n".join(tips)
    return discord.Embed(
        title=msg.MSG_SHOULDER_TITLE,
        description=desc,
        color=msg.MSG_SHOULDER_EMBED_COLOR,
    )
