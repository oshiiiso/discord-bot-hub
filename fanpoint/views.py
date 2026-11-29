"""ショップ・アンケート・ランキング用の永続 View。"""

from __future__ import annotations

import discord

from fanpoint import messages as msg
from fanpoint import arts
from fanpoint import gacha_fx
from fanpoint import pets
from fanpoint import ranking
from fanpoint import shop_colors
from fanpoint import shop_panel
from fanpoint import shop_shoulders
from bot_perms import ensure_guild_perms
from fanpoint.config import (
    FANPOINT_ART_ALBUM_PAGE_SIZE,
    FANPOINT_ART_COST,
    FANPOINT_ENABLED,
    FANPOINT_EXCLUDE_ROLE_IDS,
    FANPOINT_OMIKUJI_MAX,
    FANPOINT_OMIKUJI_MIN,
    FANPOINT_PET_ALBUM_PAGE_SIZE,
    FANPOINT_PET_COST,
    FANPOINT_POLL_MENTION_EVERYONE,
)
from fanpoint.omikuji_fortunes import rank_band_stats
from fanpoint.points import balance, roll_omikuji

from fanpoint.polls import (
    format_results_text,
    get_active,
    is_active_message,
    poll_header,
    vote,
)
from fanpoint.shop_colors import EquipMode
from fanpoint.storage import get_store
from logging_config import get_logger
from replies import ack_component, defer_component_ephemeral, send_ephemeral

logger = get_logger(__name__)

CUSTOM_BALANCE = "fanpoint:balance"
CUSTOM_OMIKUJI = "fanpoint:omikuji"
CUSTOM_OMIKUJI_RATES = "fanpoint:omikuji_rates"
CUSTOM_COLOR = "fanpoint:color:open"
CUSTOM_SHOULDER = "fanpoint:shoulder:open"
# 色・肩書きの ephemeral 装備 UI は custom_id なし（付け替え時の衝突防止）
# 未実装枠（パネル配置・custom_id 予約）
CUSTOM_CARD = "fanpoint:card:open"
CUSTOM_CARD_SEAL = "fanpoint:card:seal"
CUSTOM_PET_GACHA = "fanpoint:pet:gacha"
CUSTOM_PET_ALBUM = "fanpoint:pet:album"
CUSTOM_ART_GACHA = "fanpoint:art:gacha"
CUSTOM_ART_ALBUM = "fanpoint:art:album"
CUSTOM_POLL_A = "fanpoint:poll:a"
CUSTOM_POLL_B = "fanpoint:poll:b"


def _excluded(member: discord.Member | None) -> bool:
    if member is None:
        return True
    if member.bot:
        return True
    ids = {r.id for r in member.roles}
    return bool(ids & FANPOINT_EXCLUDE_ROLE_IDS)


async def _edit_color_panel(
    interaction: discord.Interaction,
    *,
    store,
    member: discord.Member,
    preview_role_id: int | None,
) -> None:
    view = ColorEquipView(member, store, preview_role_id=preview_role_id)
    embed = shop_panel.build_color_embed(
        store,
        member.id,
        guild=interaction.guild,
        preview_role_id=preview_role_id,
    )
    if interaction.response.is_done():
        await interaction.edit_original_response(embed=embed, view=view)
    else:
        await interaction.response.edit_message(embed=embed, view=view)


async def _edit_shoulder_panel(
    interaction: discord.Interaction,
    *,
    store,
    member: discord.Member,
    preview_role_id: int | None,
) -> None:
    view = ShoulderEquipView(member, store, preview_role_id=preview_role_id)
    embed = shop_panel.build_shoulder_embed(
        store,
        member.id,
        preview_role_id=preview_role_id,
    )
    if interaction.response.is_done():
        await interaction.edit_original_response(embed=embed, view=view)
    else:
        await interaction.response.edit_message(embed=embed, view=view)


class ShopPanelView(discord.ui.LayoutView):
    """Components V2: 文言とボタンを交互配置。"""

    def __init__(self) -> None:
        super().__init__(timeout=None)
        # 在庫0はパネル生成時に disabled（プール変更後は refresh_shop_panel）
        from fanpoint import seals as seal_mod

        color_empty = not shop_colors.color_items()
        shoulder_empty = not shop_shoulders.shoulder_items()
        seal_empty = not seal_mod.list_buyable_seals()
        pet_empty = not pets.gacha_entries()
        art_empty = not arts.gacha_entries()

        self.add_item(discord.ui.TextDisplay(shop_panel.build_shop_header()))
        self.add_item(discord.ui.ActionRow(_ShopBalanceButton()))
        self.add_item(discord.ui.Separator(spacing=discord.SeparatorSpacing.large))
        self.add_item(discord.ui.TextDisplay(msg.MSG_SHOP_SECTION_FREE))
        self.add_item(
            discord.ui.ActionRow(_ShopOmikujiButton(), _ShopOmikujiRatesButton())
        )
        self.add_item(discord.ui.Separator(spacing=discord.SeparatorSpacing.large))
        self.add_item(discord.ui.TextDisplay(shop_panel.build_exchange_section()))
        self.add_item(
            discord.ui.ActionRow(
                _ShopColorButton(disabled=color_empty),
                _ShopShoulderButton(disabled=shoulder_empty),
            )
        )
        self.add_item(discord.ui.Separator(spacing=discord.SeparatorSpacing.large))
        self.add_item(discord.ui.TextDisplay(shop_panel.build_gacha_section()))
        self.add_item(
            discord.ui.ActionRow(
                _ShopPetGachaButton(disabled=pet_empty),
                _ShopPetAlbumButton(),
            )
        )
        self.add_item(
            discord.ui.ActionRow(
                _ShopArtGachaButton(disabled=art_empty),
                _ShopArtAlbumButton(),
                _ShopArtSubmitButton(),
            )
        )
        self.add_item(discord.ui.Separator(spacing=discord.SeparatorSpacing.large))
        self.add_item(discord.ui.TextDisplay(shop_panel.build_card_section()))
        self.add_item(
            discord.ui.ActionRow(
                _ShopCardButton(),
                _ShopCardSealButton(disabled=seal_empty),
            )
        )


class _ShopCardButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_BTN_CARD,
            style=discord.ButtonStyle.secondary,
            custom_id=CUSTOM_CARD,
            emoji=msg.MSG_EMOJI_CARD,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        from replies import defer_component_ephemeral

        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        if not await defer_component_ephemeral(interaction):
            return
        try:
            from fanpoint.card_views import open_card_editor

            await open_card_editor(interaction)
        except Exception:
            logger.exception("プロフィールカード表示に失敗しました code=FP-CARD-UI-01")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-CARD-UI-01"))


class _ShopCardSealButton(discord.ui.Button):
    def __init__(self, *, disabled: bool = False) -> None:
        super().__init__(
            label=msg.MSG_BTN_CARD_SEAL,
            style=discord.ButtonStyle.primary,
            custom_id=CUSTOM_CARD_SEAL,
            emoji=msg.MSG_EMOJI_CARD_SEAL,
            disabled=disabled,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        if not await ack_component(interaction):
            return
        try:
            from fanpoint.card_views import open_seal_shop

            await open_seal_shop(interaction)
        except Exception:
            logger.exception("シールショップ表示に失敗しました code=FP-CARD-SEAL-UI-01")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-CARD-SEAL-UI-01"))


class _ShopPetGachaButton(discord.ui.Button):
    def __init__(self, *, disabled: bool = False) -> None:
        super().__init__(
            label=msg.MSG_BTN_PET_GACHA.format(price=int(FANPOINT_PET_COST))[:80],
            style=discord.ButtonStyle.primary,
            custom_id=CUSTOM_PET_GACHA,
            emoji=msg.MSG_EMOJI_PET_GACHA,
            disabled=disabled,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        uid = interaction.user.id
        if not gacha_fx.try_begin_roll("pet", uid):
            await send_ephemeral(interaction, gacha_fx.busy_message("pet"))
            return
        if not await defer_component_ephemeral(interaction):
            gacha_fx.end_roll("pet", uid)
            return
        try:
            store = get_store()
            status, entry, price = pets.roll_gacha(store, uid)
            if status == "cooldown":
                sec = max(1, int(pets.cooldown_remaining(uid) + 0.999))
                await send_ephemeral(
                    interaction,
                    msg.MSG_PET_GACHA_COOLDOWN.format(seconds=sec),
                )
                return
            if status == "empty":
                await send_ephemeral(interaction, msg.MSG_PET_GACHA_EMPTY)
                return
            if status == "complete":
                await send_ephemeral(interaction, msg.MSG_PET_GACHA_COMPLETE)
                return
            if status == "insufficient":
                _, total = balance(store, uid)
                await send_ephemeral(
                    interaction,
                    msg.MSG_PET_GACHA_INSUFFICIENT.format(price=price, total=total),
                )
                return
            if entry is None or not entry.path.is_file():
                logger.warning(
                    "ガチャ当選画像なし id=%s code=FP-PET-FILE-01",
                    getattr(entry, "id", None),
                )
                await send_ephemeral(
                    interaction,
                    msg.MSG_PET_FILE_MISSING.format(code="FP-PET-FILE-01"),
                )
                return
            _, total = balance(store, uid)
            has_title = bool((entry.display_name or "").strip())
            title_block = shop_panel.gacha_title_block(
                entry.label(),
                has_title=has_title,
                titled=msg.MSG_PET_GACHA_TITLE,
                id_only=msg.MSG_PET_GACHA_ID_ONLY,
            )
            await gacha_fx.play_gacha_fx(
                interaction,
                kind="pet",
                rolling_1=msg.MSG_PET_GACHA_ROLLING_1,
                rolling_2=msg.MSG_PET_GACHA_ROLLING_2,
                result_content=msg.MSG_PET_GACHA_OK.format(
                    title_block=title_block, price=price, total=total
                ),
                image_path=entry.path,
                filename=entry.path.name,
            )
            if not pets.gacha_entries():
                from fanpoint.shop_panel_refresh import refresh_shop_panel

                await refresh_shop_panel(interaction.client)
        except Exception:
            logger.exception("ペットガチャに失敗しました code=FP-PET-GACHA-01")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-PET-GACHA-01"))
        finally:
            gacha_fx.end_roll("pet", uid)


class _ShopPetAlbumButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_BTN_PET_ALBUM,
            style=discord.ButtonStyle.secondary,
            custom_id=CUSTOM_PET_ALBUM,
            emoji=msg.MSG_EMOJI_PET_ALBUM,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        if not await defer_component_ephemeral(interaction):
            return
        try:
            await _send_pet_album(interaction, page=0)
        except Exception:
            logger.exception("ペット所持一覧に失敗しました code=FP-PET-ALBUM-01")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-PET-ALBUM-01"))


async def _author_display_name(
    guild: discord.Guild | None,
    author_id: int,
) -> str:
    if author_id <= 0 or guild is None:
        return msg.MSG_ART_AUTHOR_UNKNOWN
    member = guild.get_member(author_id)
    if member is not None:
        return member.display_name
    try:
        member = await guild.fetch_member(author_id)
        return member.display_name
    except Exception:
        return msg.MSG_ART_AUTHOR_UNKNOWN


class _ShopArtGachaButton(discord.ui.Button):
    def __init__(self, *, disabled: bool = False) -> None:
        super().__init__(
            label=msg.MSG_BTN_ART_GACHA.format(price=int(FANPOINT_ART_COST))[:80],
            style=discord.ButtonStyle.primary,
            custom_id=CUSTOM_ART_GACHA,
            emoji=msg.MSG_EMOJI_ART_GACHA,
            disabled=disabled,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        uid = interaction.user.id
        if not gacha_fx.try_begin_roll("art", uid):
            await send_ephemeral(interaction, gacha_fx.busy_message("art"))
            return
        if not await defer_component_ephemeral(interaction):
            gacha_fx.end_roll("art", uid)
            return
        try:
            store = get_store()
            status, entry, price = arts.roll_gacha(store, uid)
            if status == "cooldown":
                sec = max(1, int(arts.cooldown_remaining(uid) + 0.999))
                await send_ephemeral(
                    interaction,
                    msg.MSG_ART_GACHA_COOLDOWN.format(seconds=sec),
                )
                return
            if status == "empty":
                await send_ephemeral(interaction, msg.MSG_ART_GACHA_EMPTY)
                return
            if status == "complete":
                await send_ephemeral(interaction, msg.MSG_ART_GACHA_COMPLETE)
                return
            if status == "insufficient":
                _, total = balance(store, uid)
                await send_ephemeral(
                    interaction,
                    msg.MSG_ART_GACHA_INSUFFICIENT.format(price=price, total=total),
                )
                return
            if entry is None or not entry.path.is_file():
                logger.warning(
                    "絵ガチャ当選画像なし id=%s code=FP-ART-FILE-01",
                    getattr(entry, "id", None),
                )
                await send_ephemeral(
                    interaction,
                    msg.MSG_ART_FILE_MISSING.format(code="FP-ART-FILE-01"),
                )
                return
            _, total = balance(store, uid)
            author = await _author_display_name(interaction.guild, entry.author_id)
            has_title = bool((entry.display_name or "").strip())
            title_block = shop_panel.gacha_title_block(
                entry.label(),
                has_title=has_title,
                titled=msg.MSG_ART_GACHA_TITLE,
                id_only=msg.MSG_ART_GACHA_ID_ONLY,
            )
            await gacha_fx.play_gacha_fx(
                interaction,
                kind="art",
                rolling_1=msg.MSG_ART_GACHA_ROLLING_1,
                rolling_2=msg.MSG_ART_GACHA_ROLLING_2,
                result_content=msg.MSG_ART_GACHA_OK.format(
                    title_block=title_block,
                    author=author,
                    price=price,
                    total=total,
                ),
                image_path=entry.path,
                filename=entry.path.name,
            )
            if not arts.gacha_entries():
                from fanpoint.shop_panel_refresh import refresh_shop_panel

                await refresh_shop_panel(interaction.client)
        except Exception:
            logger.exception("絵ガチャに失敗しました code=FP-ART-GACHA-01")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-ART-GACHA-01"))
        finally:
            gacha_fx.end_roll("art", uid)


class _ShopArtAlbumButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_BTN_ART_ALBUM,
            style=discord.ButtonStyle.secondary,
            custom_id=CUSTOM_ART_ALBUM,
            emoji=msg.MSG_EMOJI_ART_ALBUM,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        if not await defer_component_ephemeral(interaction):
            return
        try:
            await _send_art_album(interaction, page=0)
        except Exception:
            logger.exception("絵所持一覧に失敗しました code=FP-ART-ALBUM-01")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-ART-ALBUM-01"))


class _ShopArtSubmitButton(discord.ui.Button):
    def __init__(self) -> None:
        from fanpoint.art_submit_views import CUSTOM_ART_SUBMIT

        super().__init__(
            label=msg.MSG_BTN_ART_SUBMIT,
            style=discord.ButtonStyle.secondary,
            custom_id=CUSTOM_ART_SUBMIT,
            emoji=msg.MSG_EMOJI_ART_SUBMIT,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        from fanpoint.art_submit_views import ArtSubmitModal

        await interaction.response.send_modal(ArtSubmitModal())


def _album_caption(
    *,
    page: int,
    pages: int,
    total: int,
    items: list[tuple[pets.PetEntry, dict]] | None = None,
) -> str:
    details = shop_panel.format_pet_album_details(items or [])
    return msg.MSG_PET_ALBUM_CAPTION.format(
        page=page + 1,
        pages=pages,
        total=total,
        per_page=int(FANPOINT_PET_ALBUM_PAGE_SIZE),
        details=details,
    )


async def _art_album_caption(
    interaction: discord.Interaction,
    *,
    page: int,
    pages: int,
    total: int,
    items: list[tuple[arts.ArtEntry, dict]] | None = None,
) -> str:
    details = await shop_panel.format_art_album_details(
        items or [],
        guild=interaction.guild,
        author_name=_author_display_name,
    )
    return msg.MSG_ART_ALBUM_CAPTION.format(
        page=page + 1,
        pages=pages,
        total=total,
        per_page=int(FANPOINT_ART_ALBUM_PAGE_SIZE),
        details=details,
    )


async def _send_pet_album(interaction: discord.Interaction, *, page: int) -> None:
    store = get_store()
    items, cur, pages, total = pets.album_grid(store, interaction.user.id, page=page)
    if total <= 0 or not items:
        await send_ephemeral(interaction, msg.MSG_PET_ALBUM_EMPTY, persist=True)
        return
    files = pets.album_attachments(items)
    if not files:
        logger.warning("ペット所持一覧の画像なし user=%s code=FP-PET-FILE-02", interaction.user.id)
        await send_ephemeral(
            interaction,
            msg.MSG_PET_FILE_MISSING.format(code="FP-PET-FILE-02"),
            persist=True,
        )
        return
    view = PetAlbumView(owner_id=interaction.user.id, page=cur, pages=pages)
    await send_ephemeral(
        interaction,
        _album_caption(page=cur, pages=pages, total=total, items=items),
        files=files,
        view=view,
        persist=True,
    )


async def _send_art_album(interaction: discord.Interaction, *, page: int) -> None:
    store = get_store()
    items, cur, pages, total = arts.album_grid(store, interaction.user.id, page=page)
    if total <= 0 or not items:
        await send_ephemeral(interaction, msg.MSG_ART_ALBUM_EMPTY, persist=True)
        return
    files = arts.album_attachments(items)
    if not files:
        logger.warning("絵所持一覧の画像なし user=%s code=FP-ART-FILE-02", interaction.user.id)
        await send_ephemeral(
            interaction,
            msg.MSG_ART_FILE_MISSING.format(code="FP-ART-FILE-02"),
            persist=True,
        )
        return
    view = ArtAlbumView(owner_id=interaction.user.id, page=cur, pages=pages)
    await send_ephemeral(
        interaction,
        await _art_album_caption(interaction, page=cur, pages=pages, total=total, items=items),
        files=files,
        view=view,
        persist=True,
    )


class PetAlbumView(discord.ui.View):
    def __init__(self, *, owner_id: int, page: int, pages: int) -> None:
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.page = page
        self.pages = pages
        at_start = page <= 0
        at_end = page >= pages - 1
        first_btn = discord.ui.Button(
            label=msg.MSG_BTN_PET_FIRST,
            style=discord.ButtonStyle.secondary,
            disabled=at_start,
            row=0,
        )
        prev_btn = discord.ui.Button(
            label=msg.MSG_BTN_PET_PREV,
            style=discord.ButtonStyle.secondary,
            disabled=at_start,
            row=0,
        )
        next_btn = discord.ui.Button(
            label=msg.MSG_BTN_PET_NEXT,
            style=discord.ButtonStyle.secondary,
            disabled=at_end,
            row=0,
        )
        last_btn = discord.ui.Button(
            label=msg.MSG_BTN_PET_LAST,
            style=discord.ButtonStyle.secondary,
            disabled=at_end,
            row=0,
        )

        async def _guard(interaction: discord.Interaction) -> bool:
            if interaction.user.id != self.owner_id:
                await send_ephemeral(interaction, msg.MSG_ALBUM_NOT_YOURS)
                return False
            return await ack_component(interaction)

        async def _first(interaction: discord.Interaction) -> None:
            if not await _guard(interaction):
                return
            await _edit_pet_album(interaction, owner_id=self.owner_id, page=0)

        async def _prev(interaction: discord.Interaction) -> None:
            if not await _guard(interaction):
                return
            await _edit_pet_album(interaction, owner_id=self.owner_id, page=self.page - 1)

        async def _next(interaction: discord.Interaction) -> None:
            if not await _guard(interaction):
                return
            await _edit_pet_album(interaction, owner_id=self.owner_id, page=self.page + 1)

        async def _last(interaction: discord.Interaction) -> None:
            if not await _guard(interaction):
                return
            await _edit_pet_album(interaction, owner_id=self.owner_id, page=self.pages - 1)

        first_btn.callback = _first  # type: ignore[method-assign]
        prev_btn.callback = _prev  # type: ignore[method-assign]
        next_btn.callback = _next  # type: ignore[method-assign]
        last_btn.callback = _last  # type: ignore[method-assign]
        self.add_item(first_btn)
        self.add_item(prev_btn)
        self.add_item(next_btn)
        self.add_item(last_btn)


async def _edit_pet_album(
    interaction: discord.Interaction,
    *,
    owner_id: int,
    page: int,
) -> None:
    try:
        store = get_store()
        items, cur, pages, total = pets.album_grid(store, owner_id, page=page)
        if total <= 0 or not items:
            await interaction.edit_original_response(
                content=msg.MSG_PET_ALBUM_EMPTY,
                attachments=[],
                view=None,
            )
            return
        files = pets.album_attachments(items)
        if not files:
            logger.warning(
                "ペット所持ページ画像なし user=%s page=%s code=FP-PET-FILE-02",
                owner_id,
                page,
            )
            await interaction.edit_original_response(
                content=msg.MSG_PET_FILE_MISSING.format(code="FP-PET-FILE-02"),
                attachments=[],
                view=None,
            )
            return
        view = PetAlbumView(owner_id=owner_id, page=cur, pages=pages)
        await interaction.edit_original_response(
            content=_album_caption(page=cur, pages=pages, total=total, items=items),
            attachments=files,
            view=view,
        )
    except Exception:
        logger.exception("ペット所持ページ更新に失敗しました code=FP-PET-ALBUM-01")
        try:
            await interaction.edit_original_response(
                content=msg.MSG_ERR_GENERIC.format(code="FP-PET-ALBUM-01"),
                attachments=[],
                view=None,
            )
        except discord.HTTPException:
            pass


class ArtAlbumView(discord.ui.View):
    def __init__(self, *, owner_id: int, page: int, pages: int) -> None:
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.page = page
        self.pages = pages
        at_start = page <= 0
        at_end = page >= pages - 1
        first_btn = discord.ui.Button(
            label=msg.MSG_BTN_ART_FIRST,
            style=discord.ButtonStyle.secondary,
            disabled=at_start,
            row=0,
        )
        prev_btn = discord.ui.Button(
            label=msg.MSG_BTN_ART_PREV,
            style=discord.ButtonStyle.secondary,
            disabled=at_start,
            row=0,
        )
        next_btn = discord.ui.Button(
            label=msg.MSG_BTN_ART_NEXT,
            style=discord.ButtonStyle.secondary,
            disabled=at_end,
            row=0,
        )
        last_btn = discord.ui.Button(
            label=msg.MSG_BTN_ART_LAST,
            style=discord.ButtonStyle.secondary,
            disabled=at_end,
            row=0,
        )

        async def _guard(interaction: discord.Interaction) -> bool:
            if interaction.user.id != self.owner_id:
                await send_ephemeral(interaction, msg.MSG_ALBUM_NOT_YOURS)
                return False
            return await ack_component(interaction)

        async def _first(interaction: discord.Interaction) -> None:
            if not await _guard(interaction):
                return
            await _edit_art_album(interaction, owner_id=self.owner_id, page=0)

        async def _prev(interaction: discord.Interaction) -> None:
            if not await _guard(interaction):
                return
            await _edit_art_album(interaction, owner_id=self.owner_id, page=self.page - 1)

        async def _next(interaction: discord.Interaction) -> None:
            if not await _guard(interaction):
                return
            await _edit_art_album(interaction, owner_id=self.owner_id, page=self.page + 1)

        async def _last(interaction: discord.Interaction) -> None:
            if not await _guard(interaction):
                return
            await _edit_art_album(interaction, owner_id=self.owner_id, page=self.pages - 1)

        first_btn.callback = _first  # type: ignore[method-assign]
        prev_btn.callback = _prev  # type: ignore[method-assign]
        next_btn.callback = _next  # type: ignore[method-assign]
        last_btn.callback = _last  # type: ignore[method-assign]
        self.add_item(first_btn)
        self.add_item(prev_btn)
        self.add_item(next_btn)
        self.add_item(last_btn)


async def _edit_art_album(
    interaction: discord.Interaction,
    *,
    owner_id: int,
    page: int,
) -> None:
    try:
        store = get_store()
        items, cur, pages, total = arts.album_grid(store, owner_id, page=page)
        if total <= 0 or not items:
            await interaction.edit_original_response(
                content=msg.MSG_ART_ALBUM_EMPTY,
                attachments=[],
                view=None,
            )
            return
        files = arts.album_attachments(items)
        if not files:
            logger.warning(
                "絵所持ページ画像なし user=%s page=%s code=FP-ART-FILE-02",
                owner_id,
                page,
            )
            await interaction.edit_original_response(
                content=msg.MSG_ART_FILE_MISSING.format(code="FP-ART-FILE-02"),
                attachments=[],
                view=None,
            )
            return
        view = ArtAlbumView(owner_id=owner_id, page=cur, pages=pages)
        await interaction.edit_original_response(
            content=await _art_album_caption(
                interaction, page=cur, pages=pages, total=total, items=items
            ),
            attachments=files,
            view=view,
        )
    except Exception:
        logger.exception("絵所持ページ更新に失敗しました code=FP-ART-ALBUM-01")
        try:
            await interaction.edit_original_response(
                content=msg.MSG_ERR_GENERIC.format(code="FP-ART-ALBUM-01"),
                attachments=[],
                view=None,
            )
        except discord.HTTPException:
            pass


class _ShopBalanceButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_BTN_BALANCE,
            style=discord.ButtonStyle.secondary,
            custom_id=CUSTOM_BALANCE,
            emoji=msg.MSG_EMOJI_BALANCE,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        try:
            await send_ephemeral(
                interaction,
                shop_panel.build_balance_text(get_store(), interaction.user.id),
                persist=True,
            )
        except Exception:
            logger.exception("残高表示に失敗しました code=FP-BAL-01")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-BAL-01"))


class _ShopOmikujiButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_BTN_OMIKUJI,
            style=discord.ButtonStyle.success,
            custom_id=CUSTOM_OMIKUJI,
            emoji=msg.MSG_EMOJI_OMIKUJI,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        try:
            from fanpoint.textfmt import quote

            store = get_store()
            status, pts, rank, text = roll_omikuji(store, interaction.user.id)
            text_block = quote(text)
            body = (
                msg.MSG_OMIKUJI_DONE.format(pts=pts, rank=rank, text_block=text_block)
                if status == "done"
                else msg.MSG_OMIKUJI_RESULT.format(pts=pts, rank=rank, text_block=text_block)
            )
            await send_ephemeral(interaction, body, persist=True)
        except Exception:
            logger.exception("おみくじ処理に失敗しました code=FP-OMIKUJI-01")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-OMIKUJI-01"))


class _ShopOmikujiRatesButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_BTN_OMIKUJI_RATES,
            style=discord.ButtonStyle.secondary,
            custom_id=CUSTOM_OMIKUJI_RATES,
            emoji=msg.MSG_EMOJI_OMIKUJI_RATES,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        try:
            lo = FANPOINT_OMIKUJI_MIN
            hi = FANPOINT_OMIKUJI_MAX
            rows = []
            for rank, pts_lo, pts_hi, _count, ratio in rank_band_stats(lo, hi):
                # 運勢名は最大3文字想定。全角スペースで桁を揃える
                rank_cell = rank + ("　" * max(0, 3 - len(rank)))
                pct = round(ratio * 100)
                rows.append(
                    msg.MSG_OMIKUJI_RATES_ROW.format(
                        rank=rank_cell,
                        pct=pct,
                        pts_lo=pts_lo,
                        pts_hi=pts_hi,
                    )
                )
            await send_ephemeral(
                interaction,
                msg.MSG_OMIKUJI_RATES.format(lo=lo, hi=hi, rows="\n".join(rows)),
                persist=True,
            )
        except Exception:
            logger.exception("おみくじ確率表示に失敗しました code=FP-OMIKUJI-02")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-OMIKUJI-02"))


class _ShopColorButton(discord.ui.Button):

    def __init__(self, *, disabled: bool = False) -> None:
        super().__init__(
            label=msg.MSG_BTN_COLOR,
            style=discord.ButtonStyle.primary,
            custom_id=CUSTOM_COLOR,
            emoji=msg.MSG_EMOJI_COLOR,
            disabled=disabled,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        items = shop_colors.color_items()
        if not items:
            await send_ephemeral(interaction, msg.MSG_COLOR_EMPTY)
            return
        try:
            store = get_store()
            shop_colors.purge_expired(store, interaction.user.id, save=True)
            preview_id = shop_colors.equipped_id(store.user(interaction.user.id))
            view = ColorEquipView(interaction.user, store, preview_role_id=preview_id)
            await send_ephemeral(
                interaction,
                embed=shop_panel.build_color_embed(
                    store,
                    interaction.user.id,
                    guild=interaction.guild,
                    preview_role_id=preview_id,
                ),
                view=view,
                persist=True,
            )
        except Exception:
            logger.exception("色ショップ表示に失敗しました code=FP-COLOR-UI-01")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-COLOR-UI-01"))


class _ShopShoulderButton(discord.ui.Button):
    def __init__(self, *, disabled: bool = False) -> None:
        super().__init__(
            label=msg.MSG_BTN_SHOULDER,
            style=discord.ButtonStyle.primary,
            custom_id=CUSTOM_SHOULDER,
            emoji=msg.MSG_EMOJI_SHOULDER,
            disabled=disabled,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        items = shop_shoulders.shoulder_items()
        if not items:
            await send_ephemeral(interaction, msg.MSG_SHOULDER_EMPTY)
            return
        try:
            store = get_store()
            shop_shoulders.purge_expired(store, interaction.user.id, save=True)
            preview_id = shop_shoulders.equipped_id(store.user(interaction.user.id))
            view = ShoulderEquipView(interaction.user, store, preview_role_id=preview_id)
            await send_ephemeral(
                interaction,
                embed=shop_panel.build_shoulder_embed(
                    store,
                    interaction.user.id,
                    preview_role_id=preview_id,
                ),
                view=view,
                persist=True,
            )
        except Exception:
            logger.exception("肩書きショップ表示に失敗しました code=FP-SHOULDER-UI-01")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-SHOULDER-UI-01"))


class ColorEquipView(discord.ui.View):
    """メニューでプレビュー → 常設／期間ボタンで購入・装備。"""

    def __init__(
        self,
        member: discord.Member,
        store,
        *,
        preview_role_id: int | None = None,
    ) -> None:
        super().__init__(timeout=180)
        self.member_id = member.id
        self.preview_role_id = preview_role_id
        self.add_item(_ColorSelect(member, store, preview_role_id=preview_role_id))
        self.add_item(
            _ColorModeButton(member, store, preview_role_id=preview_role_id, mode="perm")
        )
        self.add_item(
            _ColorModeButton(member, store, preview_role_id=preview_role_id, mode="rental")
        )
        self.add_item(_ColorUnequipButton())


class _ColorSelect(discord.ui.Select["ColorEquipView"]):
    def __init__(
        self,
        member: discord.Member,
        store,
        *,
        preview_role_id: int | None = None,
    ) -> None:
        shop_colors.purge_expired(store, member.id, save=True)
        items = shop_colors.color_items()
        user = store.user(member.id)
        owned = shop_colors.owned_ids(user)
        rentals = shop_colors.rental_expires_map(user)
        equipped = shop_colors.equipped_id(user)
        options: list[discord.SelectOption] = []
        for item in items[:25]:
            if item.role_id == equipped:
                label = msg.MSG_COLOR_LABEL_EQUIPPED.format(label=item.label)
                desc = msg.MSG_COLOR_OPT_SWAP
            elif item.role_id in rentals:
                when = shop_colors.format_expires_ja(rentals[item.role_id])
                label = msg.MSG_COLOR_LABEL_RENTAL.format(label=item.label, when=when)
                desc = msg.MSG_COLOR_OPT_EXPIRES.format(when=when)
            elif item.role_id in owned:
                label = msg.MSG_COLOR_LABEL_OWNED.format(label=item.label)
                desc = msg.MSG_COLOR_OPT_SWAP
            else:
                label = msg.MSG_COLOR_LABEL_UNOWNED.format(label=item.label)
                desc = msg.MSG_COLOR_OPT_PRICE.format(
                    price=item.price, rental=item.rental_price
                )
            opt = discord.SelectOption(
                label=label[:100],
                value=str(item.role_id),
                description=desc[:100],
                default=item.role_id == (preview_role_id or equipped),
            )
            emoji = shop_colors.select_emoji(item)
            if emoji is not None:
                opt.emoji = emoji
            options.append(opt)
        super().__init__(
            placeholder=msg.MSG_COLOR_SELECT_PLACEHOLDER,
            min_values=1,
            max_values=1,
            options=options,
            row=0,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        try:
            role_id = int(self.values[0])
        except (TypeError, ValueError):
            await send_ephemeral(interaction, msg.MSG_COLOR_NOT_FOUND)
            return
        store = get_store()
        if shop_colors.find_item(role_id) is None:
            await send_ephemeral(interaction, msg.MSG_COLOR_NOT_FOUND)
            return
        try:
            await _edit_color_panel(
                interaction,
                store=store,
                member=interaction.user,
                preview_role_id=role_id,
            )
        except discord.HTTPException:
            logger.warning("色プレビュー更新に失敗しました user=%s", interaction.user.id)


class _ColorModeButton(discord.ui.Button["ColorEquipView"]):
    def __init__(
        self,
        member: discord.Member,
        store,
        *,
        preview_role_id: int | None,
        mode: EquipMode,
    ) -> None:
        label = msg.MSG_BTN_COLOR_CONFIRM_IDLE
        style = discord.ButtonStyle.primary
        emoji = None
        extend = False
        disabled = preview_role_id is None
        if preview_role_id is not None:
            item = shop_colors.find_item(preview_role_id)
            if item is not None:
                user = store.user(member.id)
                if mode == "perm":
                    if item.role_id in shop_colors.owned_ids(user):
                        label = msg.MSG_BTN_COLOR_EQUIP_PERM
                        style = discord.ButtonStyle.secondary
                    else:
                        label = msg.MSG_BTN_COLOR_BUY_PERM.format(price=item.price)
                        style = discord.ButtonStyle.success
                elif item.role_id in shop_colors.owned_ids(user):
                    label = msg.MSG_BTN_COLOR_RENTAL_BLOCKED
                    style = discord.ButtonStyle.secondary
                    disabled = True
                else:
                    eid, emode = shop_colors.equipped(user)
                    if item.role_id in shop_colors.rental_expires_map(user):
                        if eid == item.role_id and emode == "rental":
                            label = msg.MSG_BTN_COLOR_EXTEND_RENTAL.format(
                                price=item.rental_price
                            )
                            style = discord.ButtonStyle.success
                            extend = True
                        else:
                            label = msg.MSG_BTN_COLOR_EQUIP_RENTAL
                            style = discord.ButtonStyle.secondary
                    else:
                        label = msg.MSG_BTN_COLOR_BUY_RENTAL.format(price=item.rental_price)
                        style = discord.ButtonStyle.success
                emoji = shop_colors.select_emoji(item)
        super().__init__(
            label=label[:80],
            style=style,
            emoji=emoji,
            disabled=disabled,
            row=1,
        )
        self.preview_role_id = preview_role_id
        self.mode = mode
        self.extend = extend

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        parent = self.view
        role_id = parent.preview_role_id if isinstance(parent, ColorEquipView) else self.preview_role_id
        if role_id is None:
            await send_ephemeral(interaction, msg.MSG_COLOR_NEED_PREVIEW)
            return
        store = get_store()
        items = shop_colors.color_items()
        item = shop_colors.find_item(role_id, items)
        if item is None:
            await send_ephemeral(interaction, msg.MSG_COLOR_NOT_FOUND)
            return
        if interaction.guild is None or not await ensure_guild_perms(
            interaction,
            interaction.guild,
            "manage_roles",
            code="FP-COLOR-PERM-01",
            audience="user",
        ):
            return
        extend = bool(getattr(self, "extend", False))
        status, price = shop_colors.purchase_or_equip(
            store,
            interaction.user.id,
            role_id,
            mode=self.mode,
            items=items,
            extend=extend,
        )
        if status == "insufficient":
            _, total = balance(store, interaction.user.id)
            await send_ephemeral(
                interaction,
                msg.MSG_COLOR_INSUFFICIENT.format(price=price, total=total),
            )
            return
        if status == "blocked_perm":
            await send_ephemeral(interaction, msg.MSG_COLOR_RENTAL_BLOCKED)
            return
        if status == "not_found":
            await send_ephemeral(interaction, msg.MSG_COLOR_NOT_FOUND)
            return
        err = await shop_colors.sync_member_roles(
            interaction.user,
            equip_role_id=role_id,
            shop_ids=shop_colors.shop_role_ids(items),
        )
        if err:
            logger.warning("色付与失敗 user=%s detail=%s code=FP-COLOR-ROLE-01", interaction.user.id, err)
            await send_ephemeral(
                interaction,
                msg.MSG_COLOR_ROLE_FAIL.format(code="FP-COLOR-ROLE-01"),
            )
            return
        spent = price if status == "ok_purchase" else 0
        try:
            shop_colors.commit_own_and_equip(
                store, interaction.user.id, role_id, mode=self.mode, spent=spent
            )
        except Exception:
            logger.exception("色購入の点消費に失敗しました code=FP-COLOR-SPEND-01")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-COLOR-SPEND-01"))
            return
        try:
            await _edit_color_panel(
                interaction,
                store=store,
                member=interaction.user,
                preview_role_id=role_id,
            )
        except discord.HTTPException:
            logger.warning("色装備後のパネル更新に失敗しました user=%s", interaction.user.id)
        _, total = balance(store, interaction.user.id)
        if spent > 0:
            await send_ephemeral(
                interaction,
                msg.MSG_COLOR_BOUGHT.format(label=item.label, price=spent, total=total),
                persist=True,
            )
        else:
            await send_ephemeral(interaction, msg.MSG_COLOR_EQUIPPED.format(label=item.label))


class _ColorUnequipButton(discord.ui.Button["ColorEquipView"]):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_BTN_COLOR_UNEQUIP,
            style=discord.ButtonStyle.secondary,
            row=2,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        if interaction.guild is None or not await ensure_guild_perms(
            interaction,
            interaction.guild,
            "manage_roles",
            code="FP-COLOR-PERM-01",
            audience="user",
        ):
            return
        store = get_store()
        items = shop_colors.color_items()
        err = await shop_colors.sync_member_roles(
            interaction.user,
            equip_role_id=None,
            shop_ids=shop_colors.shop_role_ids(items),
        )
        if err:
            logger.warning("色解除失敗 user=%s detail=%s code=FP-COLOR-ROLE-02", interaction.user.id, err)
            await send_ephemeral(
                interaction,
                msg.MSG_COLOR_ROLE_FAIL.format(code="FP-COLOR-ROLE-02"),
            )
            return
        shop_colors.commit_unequip(store, interaction.user.id)
        try:
            await _edit_color_panel(
                interaction,
                store=store,
                member=interaction.user,
                preview_role_id=None,
            )
        except discord.HTTPException:
            logger.warning("色解除後のパネル更新に失敗しました user=%s", interaction.user.id)
        await send_ephemeral(interaction, msg.MSG_COLOR_UNEQUIPPED)


class ShoulderEquipView(discord.ui.View):
    def __init__(
        self,
        member: discord.Member,
        store,
        *,
        preview_role_id: int | None = None,
    ) -> None:
        super().__init__(timeout=180)
        self.member_id = member.id
        self.preview_role_id = preview_role_id
        self.add_item(_ShoulderSelect(member, store, preview_role_id=preview_role_id))
        self.add_item(
            _ShoulderModeButton(member, store, preview_role_id=preview_role_id, mode="perm")
        )
        self.add_item(
            _ShoulderModeButton(member, store, preview_role_id=preview_role_id, mode="rental")
        )
        self.add_item(_ShoulderUnequipButton())


class _ShoulderSelect(discord.ui.Select["ShoulderEquipView"]):
    def __init__(
        self,
        member: discord.Member,
        store,
        *,
        preview_role_id: int | None = None,
    ) -> None:
        shop_shoulders.purge_expired(store, member.id, save=True)
        items = shop_shoulders.shoulder_items()
        user = store.user(member.id)
        owned = shop_shoulders.owned_ids(user)
        rentals = shop_shoulders.rental_expires_map(user)
        equipped = shop_shoulders.equipped_id(user)
        options: list[discord.SelectOption] = []
        for item in items[:25]:
            if item.role_id == equipped:
                label = msg.MSG_SHOULDER_LABEL_EQUIPPED.format(label=item.label)
                desc = msg.MSG_SHOULDER_OPT_SWAP
            elif item.role_id in rentals:
                when = shop_shoulders.format_expires_ja(rentals[item.role_id])
                label = msg.MSG_SHOULDER_LABEL_RENTAL.format(label=item.label, when=when)
                desc = msg.MSG_SHOULDER_OPT_EXPIRES.format(when=when)
            elif item.role_id in owned:
                label = msg.MSG_SHOULDER_LABEL_OWNED.format(label=item.label)
                desc = msg.MSG_SHOULDER_OPT_SWAP
            else:
                label = msg.MSG_SHOULDER_LABEL_UNOWNED.format(label=item.label)
                desc = msg.MSG_SHOULDER_OPT_PRICE.format(
                    price=item.price, rental=item.rental_price
                )
            options.append(
                discord.SelectOption(
                    label=label[:100],
                    value=str(item.role_id),
                    description=desc[:100],
                    default=item.role_id == (preview_role_id or equipped),
                )
            )
        super().__init__(
            placeholder=msg.MSG_SHOULDER_SELECT_PLACEHOLDER,
            min_values=1,
            max_values=1,
            options=options,
            row=0,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        try:
            role_id = int(self.values[0])
        except (TypeError, ValueError):
            await send_ephemeral(interaction, msg.MSG_SHOULDER_NOT_FOUND)
            return
        store = get_store()
        if shop_shoulders.find_item(role_id) is None:
            await send_ephemeral(interaction, msg.MSG_SHOULDER_NOT_FOUND)
            return
        try:
            await _edit_shoulder_panel(
                interaction,
                store=store,
                member=interaction.user,
                preview_role_id=role_id,
            )
        except discord.HTTPException:
            logger.warning("肩書きプレビュー更新に失敗しました user=%s", interaction.user.id)


class _ShoulderModeButton(discord.ui.Button["ShoulderEquipView"]):
    def __init__(
        self,
        member: discord.Member,
        store,
        *,
        preview_role_id: int | None,
        mode: EquipMode,
    ) -> None:
        label = msg.MSG_BTN_SHOULDER_CONFIRM_IDLE
        style = discord.ButtonStyle.primary
        extend = False
        disabled = preview_role_id is None
        if preview_role_id is not None:
            item = shop_shoulders.find_item(preview_role_id)
            if item is not None:
                user = store.user(member.id)
                if mode == "perm":
                    if item.role_id in shop_shoulders.owned_ids(user):
                        label = msg.MSG_BTN_SHOULDER_EQUIP_PERM
                        style = discord.ButtonStyle.secondary
                    else:
                        label = msg.MSG_BTN_SHOULDER_BUY_PERM.format(price=item.price)
                        style = discord.ButtonStyle.success
                elif item.role_id in shop_shoulders.owned_ids(user):
                    label = msg.MSG_BTN_SHOULDER_RENTAL_BLOCKED
                    style = discord.ButtonStyle.secondary
                    disabled = True
                else:
                    eid, emode = shop_shoulders.equipped(user)
                    if item.role_id in shop_shoulders.rental_expires_map(user):
                        if eid == item.role_id and emode == "rental":
                            label = msg.MSG_BTN_SHOULDER_EXTEND_RENTAL.format(
                                price=item.rental_price
                            )
                            style = discord.ButtonStyle.success
                            extend = True
                        else:
                            label = msg.MSG_BTN_SHOULDER_EQUIP_RENTAL
                            style = discord.ButtonStyle.secondary
                    else:
                        label = msg.MSG_BTN_SHOULDER_BUY_RENTAL.format(price=item.rental_price)
                        style = discord.ButtonStyle.success
        super().__init__(
            label=label[:80],
            style=style,
            disabled=disabled,
            row=1,
        )
        self.preview_role_id = preview_role_id
        self.mode = mode
        self.extend = extend

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        parent = self.view
        role_id = (
            parent.preview_role_id if isinstance(parent, ShoulderEquipView) else self.preview_role_id
        )
        if role_id is None:
            await send_ephemeral(interaction, msg.MSG_SHOULDER_NEED_PREVIEW)
            return
        store = get_store()
        items = shop_shoulders.shoulder_items()
        item = shop_shoulders.find_item(role_id, items)
        if item is None:
            await send_ephemeral(interaction, msg.MSG_SHOULDER_NOT_FOUND)
            return
        if interaction.guild is None or not await ensure_guild_perms(
            interaction,
            interaction.guild,
            "manage_roles",
            code="FP-SHOULDER-PERM-01",
            audience="user",
        ):
            return
        extend = bool(getattr(self, "extend", False))
        status, price = shop_shoulders.purchase_or_equip(
            store,
            interaction.user.id,
            role_id,
            mode=self.mode,
            items=items,
            extend=extend,
        )
        if status == "insufficient":
            _, total = balance(store, interaction.user.id)
            await send_ephemeral(
                interaction,
                msg.MSG_SHOULDER_INSUFFICIENT.format(price=price, total=total),
            )
            return
        if status == "blocked_perm":
            await send_ephemeral(interaction, msg.MSG_SHOULDER_RENTAL_BLOCKED)
            return
        if status == "not_found":
            await send_ephemeral(interaction, msg.MSG_SHOULDER_NOT_FOUND)
            return
        err = await shop_shoulders.sync_member_roles(
            interaction.user,
            equip_role_id=role_id,
            shop_ids=shop_shoulders.shop_role_ids(items),
        )
        if err:
            logger.warning(
                "肩書き付与失敗 user=%s detail=%s code=FP-SHOULDER-ROLE-01",
                interaction.user.id,
                err,
            )
            await send_ephemeral(
                interaction,
                msg.MSG_SHOULDER_ROLE_FAIL.format(code="FP-SHOULDER-ROLE-01"),
            )
            return
        spent = price if status == "ok_purchase" else 0
        try:
            shop_shoulders.commit_own_and_equip(
                store, interaction.user.id, role_id, mode=self.mode, spent=spent
            )
        except Exception:
            logger.exception("肩書き購入の点消費に失敗しました code=FP-SHOULDER-SPEND-01")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-SHOULDER-SPEND-01"))
            return
        try:
            await _edit_shoulder_panel(
                interaction,
                store=store,
                member=interaction.user,
                preview_role_id=role_id,
            )
        except discord.HTTPException:
            logger.warning("肩書き装備後のパネル更新に失敗しました user=%s", interaction.user.id)
        _, total = balance(store, interaction.user.id)
        if spent > 0:
            await send_ephemeral(
                interaction,
                msg.MSG_SHOULDER_BOUGHT.format(label=item.label, price=spent, total=total),
                persist=True,
            )
        else:
            await send_ephemeral(interaction, msg.MSG_SHOULDER_EQUIPPED.format(label=item.label))


class _ShoulderUnequipButton(discord.ui.Button["ShoulderEquipView"]):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_BTN_SHOULDER_UNEQUIP,
            style=discord.ButtonStyle.secondary,
            row=2,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        if interaction.guild is None or not await ensure_guild_perms(
            interaction,
            interaction.guild,
            "manage_roles",
            code="FP-SHOULDER-PERM-01",
            audience="user",
        ):
            return
        store = get_store()
        items = shop_shoulders.shoulder_items()
        err = await shop_shoulders.sync_member_roles(
            interaction.user,
            equip_role_id=None,
            shop_ids=shop_shoulders.shop_role_ids(items),
        )
        if err:
            logger.warning(
                "肩書き解除失敗 user=%s detail=%s code=FP-SHOULDER-ROLE-02",
                interaction.user.id,
                err,
            )
            await send_ephemeral(
                interaction,
                msg.MSG_SHOULDER_ROLE_FAIL.format(code="FP-SHOULDER-ROLE-02"),
            )
            return
        shop_shoulders.commit_unequip(store, interaction.user.id)
        try:
            await _edit_shoulder_panel(
                interaction,
                store=store,
                member=interaction.user,
                preview_role_id=None,
            )
        except discord.HTTPException:
            logger.warning("肩書き解除後のパネル更新に失敗しました user=%s", interaction.user.id)
        await send_ephemeral(interaction, msg.MSG_SHOULDER_UNEQUIPPED)


class PollVoteView(discord.ui.LayoutView):
    """Components V2: 見出し・質問・集計・ボタン。"""

    def __init__(self, active: dict, *, closed: bool | None = None) -> None:
        super().__init__(timeout=None)
        is_closed = bool(active.get("closed") if closed is None else closed)
        pts = int(active.get("points") or 5)
        q = str(active.get("question") or "")
        oa = str(active.get("option_a") or "A")
        ob = str(active.get("option_b") or "B")

        # 見出し＋質問＋集計（質問は太字のまま。コードブロックだと見づらい）
        # 受付中のみ @everyone（締め後は外す。編集では再通知されない）
        head = poll_header(active, closed=is_closed)
        if not is_closed and FANPOINT_POLL_MENTION_EVERYONE:
            head = f"{msg.MSG_POLL_MENTION_EVERYONE}\n{head}"
        body = f"{head}\n\n**{q}**\n\n{format_results_text(active)}"
        self.add_item(discord.ui.TextDisplay(body))
        if not is_closed:
            self.add_item(discord.ui.TextDisplay(msg.MSG_POLL_FOOTER.format(pts=pts)))
            self.add_item(
                discord.ui.ActionRow(
                    _PollButton(oa[:80] or "A", "a", CUSTOM_POLL_A),
                    _PollButton(ob[:80] or "B", "b", CUSTOM_POLL_B),
                )
            )


class _PollButton(discord.ui.Button):
    def __init__(self, label: str, choice: str, custom_id: str) -> None:
        emoji = msg.MSG_EMOJI_POLL_A if choice == "a" else msg.MSG_EMOJI_POLL_B
        super().__init__(
            label=label,
            style=discord.ButtonStyle.primary if choice == "a" else discord.ButtonStyle.secondary,
            custom_id=custom_id,
            emoji=emoji,
        )
        self.choice = choice

    async def callback(self, interaction: discord.Interaction) -> None:
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_EXCLUDED)
            return
        store = get_store()
        try:
            active = get_active(store)
            mid = interaction.message.id if interaction.message is not None else None
            if not active or active.get("closed"):
                await send_ephemeral(interaction, msg.MSG_POLL_CLOSED)
                if interaction.message is not None:
                    try:
                        if active and is_active_message(active, mid):
                            await interaction.message.edit(
                                content=None,
                                view=PollVoteView(active, closed=True),
                            )
                        else:
                            # 別日の投稿は集計を書き換えずボタンだけ外す
                            await interaction.message.edit(view=None)
                    except discord.HTTPException:
                        pass
                return
            if not is_active_message(active, mid):
                await send_ephemeral(interaction, msg.MSG_POLL_STALE)
                if interaction.message is not None:
                    try:
                        await interaction.message.edit(view=None)
                    except discord.HTTPException:
                        pass
                return

            status, pts = vote(store, interaction.user.id, self.choice)
            if status == "closed":
                await send_ephemeral(interaction, msg.MSG_POLL_CLOSED)
                return
            if status == "denied":
                await send_ephemeral(interaction, msg.MSG_POLL_DENIED)
                return
            if status == "ok":
                await send_ephemeral(
                    interaction,
                    msg.MSG_POLL_THANKS.format(pts=pts),
                    persist=True,
                )
            else:
                await send_ephemeral(interaction, msg.MSG_POLL_CHANGED)

            active = get_active(store)
            if active and interaction.message is not None and is_active_message(active, mid):
                try:
                    await interaction.message.edit(
                        content=None, view=PollVoteView(active)
                    )
                except Exception as exc:
                    from fanpoint.discord_safe import log_message_gone_or_http

                    log_message_gone_or_http(
                        logger,
                        exc,
                        gone=f"アンケート投票後の更新スキップ（投稿なし） id={mid}",
                        other=f"アンケート投票後の更新に失敗しました id={mid}",
                    )
        except Exception:
            logger.exception("アンケート投票に失敗しました code=FP-POLL-VOTE-01")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-POLL-VOTE-01"))


def _live_rank_allowed_ids(guild: discord.Guild | None) -> set[int] | None:
    if guild is None:
        return None
    return {m.id for m in guild.members if not m.bot and not _excluded(m)}


def _rank_allowed_with_seeds(guild: discord.Guild | None) -> set[int] | frozenset[int] | None:
    from fanpoint import admin_seed

    return admin_seed.expand_allowed_ids(get_store(), _live_rank_allowed_ids(guild))


async def _send_my_rank(interaction: discord.Interaction) -> None:
    if not FANPOINT_ENABLED:
        await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
        return
    if not isinstance(interaction.user, discord.Member) or _excluded(interaction.user):
        await send_ephemeral(interaction, msg.MSG_EXCLUDED)
        return
    try:
        text = ranking.format_my_rank_text(
            get_store(),
            interaction.user.id,
            allowed_user_ids=_rank_allowed_with_seeds(interaction.guild),
        )
        await send_ephemeral(interaction, text, persist=True)
    except Exception:
        logger.exception("自分のランキング表示に失敗しました code=FP-RANK-ME-01")
        await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-RANK-ME-01"))


class RankToggleView(discord.ui.View):
    """mode に応じて選択中ボタンを緑＋✓表示にする。"""

    def __init__(self, mode: str = "monthly") -> None:
        super().__init__(timeout=None)
        self.mode = mode if mode in {"monthly", "total"} else "monthly"
        self.add_item(_RankModeButton("monthly", selected=self.mode == "monthly"))
        self.add_item(_RankModeButton("total", selected=self.mode == "total"))
        self.add_item(_RankMeButton())

    async def switch(self, interaction: discord.Interaction, mode: str) -> None:
        if not FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.MSG_FEATURE_OFF)
            return
        if not await ack_component(interaction):
            return
        store = get_store()
        try:
            allowed = _rank_allowed_with_seeds(interaction.guild)
            rows = ranking.leaderboard(store, mode=mode, allowed_user_ids=allowed)
            embed = ranking.build_toggle_embed(interaction.guild, mode, rows, store=store)
            panels = store.data.setdefault("panels", {})
            panels["rank_toggle_mode"] = mode
            store.save()
            await interaction.edit_original_response(embed=embed, view=RankToggleView(mode))
        except Exception:
            logger.exception("ランキング切替に失敗しました code=FP-RANK-TOGGLE-01")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-RANK-TOGGLE-01"))


class _RankModeButton(discord.ui.Button["RankToggleView"]):
    def __init__(self, mode: str, *, selected: bool) -> None:
        if mode == "monthly":
            label = msg.MSG_BTN_RANK_MONTHLY_ON if selected else msg.MSG_BTN_RANK_MONTHLY
            emoji = msg.MSG_EMOJI_RANK_MONTHLY
            custom_id = ranking.CUSTOM_RANK_MONTHLY
        else:
            label = msg.MSG_BTN_RANK_TOTAL_ON if selected else msg.MSG_BTN_RANK_TOTAL
            emoji = msg.MSG_EMOJI_RANK_TOTAL
            custom_id = ranking.CUSTOM_RANK_TOTAL
        super().__init__(
            label=label,
            emoji=emoji,
            style=discord.ButtonStyle.success if selected else discord.ButtonStyle.secondary,
            custom_id=custom_id,
            row=0,
        )
        self.mode = mode

    async def callback(self, interaction: discord.Interaction) -> None:
        view = self.view
        if isinstance(view, RankToggleView):
            await view.switch(interaction, self.mode)
        else:
            await RankToggleView(self.mode).switch(interaction, self.mode)


class _RankMeButton(discord.ui.Button["RankToggleView"]):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_BTN_RANK_ME,
            style=discord.ButtonStyle.secondary,
            custom_id=ranking.CUSTOM_RANK_ME + ":toggle",
            emoji=msg.MSG_EMOJI_RANK_ME,
            row=1,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await _send_my_rank(interaction)
