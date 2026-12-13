"""プロフィールカード編集 UI（ショップボタン）。"""

from __future__ import annotations

import io
from typing import Any

import discord

from bot_perms import SEND_FILE, ensure_channel_perms
from fanpoint import config as cfg
from fanpoint import messages as msg
from fanpoint import profile_card as card
from fanpoint import seals as seal_mod
from fanpoint import shop_shoulders
from fanpoint.storage import get_store
from logging_config import get_logger
from replies import ack_component, edit_original, send_ephemeral

logger = get_logger(__name__)

CUSTOM_SEAL_SHOP_SELECT = "fanpoint:sealshop:select"
CUSTOM_SEAL_SHOP_PREV = "fanpoint:sealshop:prev"
CUSTOM_SEAL_SHOP_NEXT = "fanpoint:sealshop:next"
_PAGE_PREV = "__page_prev__"
_PAGE_NEXT = "__page_next__"


def _catalog_page(items: list, page: int, *, size: int = 25) -> tuple[list, int, int]:
    """0始まり page。戻り値: chunk, page, pages。"""
    if not items:
        return [], 0, 1
    pages = (len(items) + size - 1) // size
    page = max(0, min(int(page), pages - 1))
    start = page * size
    return items[start : start + size], page, pages


def _accent_from_member(member: discord.Member) -> tuple[int, int, int] | None:
    # 装備色ロールがあればその色
    from fanpoint import shop_colors

    store = get_store()
    rid = shop_colors.equipped_id(store.user(member.id))
    if rid:
        role = member.guild.get_role(rid) if member.guild else None
        if role and role.color.value:
            c = role.color
            return (c.r, c.g, c.b)
    return None


def _shoulder_labels(member: discord.Member, role_ids: list[int]) -> list[str]:
    out: list[str] = []
    guild = member.guild
    for rid in role_ids:
        role = guild.get_role(rid) if guild else None
        if role:
            out.append(role.name)
    return out


def _merge_select_order(previous: list, values: list, *, max_n: int) -> list:
    """Select の戻りはオプション定義順になりがちなので、既存の選択順を優先してマージする。

    残っている選択は previous の順を維持し、新規だけ values 順で末尾へ足す。
    """
    chosen = set(values)
    out = [x for x in previous if x in chosen]
    seen = set(out)
    for x in values:
        if x in seen:
            continue
        out.append(x)
        seen.add(x)
        if len(out) >= max_n:
            break
    return out[:max_n]


async def _avatar_bytes(user: discord.abc.User) -> bytes | None:
    try:
        asset = user.display_avatar.replace(size=256)
        return await asset.read()
    except Exception:
        logger.warning("アバター取得失敗 user=%s", getattr(user, "id", None), exc_info=True)
        return None


async def render_for_member(
    member: discord.Member,
    *,
    games: str = "",
    activity: str = "",
    blurb: str = "",
    bg_id: str,
    frame_id: str,
    seal_ids: list[str],
    shoulder_ids: list[int],
) -> bytes:
    av = await _avatar_bytes(member)
    return card.render_profile_card(
        display_name=member.display_name,
        games=games,
        activity=activity,
        blurb=blurb,
        accent_rgb=_accent_from_member(member),
        bg_id=bg_id,
        frame_id=frame_id,
        shoulder_labels=_shoulder_labels(member, shoulder_ids),
        seal_ids=seal_ids,
        avatar_bytes=av,
    )


class CardEditorView(discord.ui.View):
    """プレビュー＋セレクト付け替え（ephemeral。custom_id なし＝同時利用の衝突防止）。"""

    def __init__(self, member: discord.Member, state: dict[str, Any]) -> None:
        super().__init__(timeout=600)
        self.member_id = member.id
        self.state = state
        self.add_item(_BgSelect(state))
        self.add_item(_FrameSelect(state))
        self.add_item(_SealSelect(member, state))
        self.add_item(_ShoulderSelect(member, state))
        self.add_item(_IntroButton())
        self.add_item(_BuySealButton())
        self.add_item(_BuyShoulderButton())
        self.add_item(_PostButton())


def _state_from_user(user: dict[str, Any]) -> dict[str, Any]:
    c = card.ensure_card(user)
    return {
        "games": str(c.get("games") or ""),
        "activity": str(c.get("activity") or ""),
        "blurb": str(c.get("blurb") or ""),
        "bg_id": str(c.get("bg_id") or card.BG_NONE),
        "frame_id": str(c.get("frame_id") or card.FRAME_NONE),
        "seal_ids": list(c.get("seal_ids") or []),
        "shoulder_ids": [int(x) for x in (c.get("shoulder_ids") or [])],
        "created": bool(c.get("created")),
    }


async def open_card_editor(interaction: discord.Interaction) -> None:
    if not isinstance(interaction.user, discord.Member):
        logger.warning("カード編集: Member ではない code=FP-CARD-01")
        await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-CARD-01"))
        return
    store = get_store()
    state = _state_from_user(store.user(interaction.user.id))
    try:
        png = await render_for_member(
            interaction.user,
            games=state["games"],
            activity=state["activity"],
            blurb=state["blurb"],
            bg_id=state["bg_id"],
            frame_id=state["frame_id"],
            seal_ids=state["seal_ids"],
            shoulder_ids=state["shoulder_ids"],
        )
    except Exception:
        logger.exception("プロフィールカード描画失敗 code=FP-CARD-RENDER-01")
        await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-CARD-RENDER-01"))
        return
    price = 0 if not state["created"] else int(cfg.FANPOINT_CARD_REGEN_PRICE)
    file = discord.File(io.BytesIO(png), filename="profile_card.png")
    view = CardEditorView(interaction.user, state)
    await send_ephemeral(
        interaction,
        content=msg.MSG_CARD_EDITOR.format(
            price=price,
            max_field=max(
                cfg.FANPOINT_CARD_GAMES_MAX,
                cfg.FANPOINT_CARD_ACTIVITY_MAX,
                cfg.FANPOINT_CARD_BLURB_MAX,
            ),
        ),
        file=file,
        view=view,
        persist=True,
    )


def _seal_shop_items(user_id: int) -> list[seal_mod.SealItem]:
    store = get_store()
    owned = seal_mod.owned_ids(store.user(user_id))
    return [s for s in seal_mod.list_buyable_seals() if s.id not in owned]


def _seal_preview_file(seal_id: str) -> discord.File | None:
    from PIL import Image

    im = seal_mod.load_seal_image(seal_id)
    if im is None:
        return None
    # プレビュー用に少し大きく見せる
    size = max(im.size[0], 256)
    im = im.resize((size, size), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    buf.seek(0)
    return discord.File(buf, filename="seal_preview.png")


def _seal_shop_content(item: seal_mod.SealItem, user_id: int) -> str:
    from fanpoint.points import balance

    _monthly, total = balance(get_store(), user_id)
    category_bit = f"（{item.category}）" if item.category else ""
    return msg.MSG_CARD_BUY_SEAL_HINT.format(
        label=item.label,
        category_bit=category_bit,
        price=item.price,
        total=total,
    )


async def open_seal_shop(
    interaction: discord.Interaction,
    *,
    card_state: dict[str, Any] | None = None,
    member_id: int | None = None,
    replace: bool = False,
    page: int = 0,
) -> None:
    """未所持シールのプレビュー＋購入 UI（gift_only 除外・§1.2）。

    カード編集から開くときは replace=True で同じ ephemeral を差し替え、
    「カードに戻る」で所持 Select を再構築する。
    """
    unowned = _seal_shop_items(interaction.user.id)
    if not unowned:
        await send_ephemeral(interaction, msg.MSG_CARD_SEAL_ALL_OWNED)
        return
    chunk, page_n, _pages = _catalog_page(unowned, page)
    preview = chunk[0] if chunk else unowned[0]
    view = SealShopView(
        unowned,
        preview_id=preview.id,
        card_state=card_state,
        member_id=member_id,
        page=page_n,
    )
    file = _seal_preview_file(preview.id)
    content = _seal_shop_content(preview, interaction.user.id)
    if replace:
        await edit_original(
            interaction,
            persist=True,
            content=content,
            embed=None,
            attachments=[file] if file is not None else [],
            view=view,
        )
        return
    kwargs: dict[str, Any] = {
        "content": content,
        "view": view,
        "persist": True,
    }
    if file is not None:
        kwargs["file"] = file
    await send_ephemeral(interaction, **kwargs)


async def restore_card_editor(
    interaction: discord.Interaction,
    *,
    member_id: int,
    state: dict[str, Any],
) -> None:
    """シール／肩書き購入画面からカード編集へ戻す（所持 Select を最新化）。"""
    member = interaction.guild.get_member(member_id) if interaction.guild else None
    if member is None and isinstance(interaction.user, discord.Member) and interaction.user.id == member_id:
        member = interaction.user
    if member is None:
        logger.warning("カード復帰: メンバー取得失敗 code=FP-CARD-02")
        await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-CARD-02"))
        return
    await _refresh(interaction, CardEditorView(member, state))


async def _refresh_seal_shop(
    interaction: discord.Interaction,
    view: "SealShopView",
    *,
    page: int | None = None,
) -> None:
    items = _seal_shop_items(interaction.user.id)
    if not items:
        if view.card_state is not None and view.member_id is not None:
            await restore_card_editor(
                interaction,
                member_id=view.member_id,
                state=view.card_state,
            )
            return
        await edit_original(
            interaction,
            persist=True,
            content=msg.MSG_CARD_SEAL_ALL_OWNED,
            attachments=[],
            view=None,
        )
        return
    page_n = view.page if page is None else int(page)
    if page is None and view.preview_id and any(s.id == view.preview_id for s in items):
        idx = next(i for i, s in enumerate(items) if s.id == view.preview_id)
        page_n = idx // 25
    chunk, page_n, _pages = _catalog_page(items, page_n)
    preview_id = (
        view.preview_id if any(s.id == view.preview_id for s in chunk) else chunk[0].id
    )
    item = next((s for s in items if s.id == preview_id), chunk[0])
    new_view = SealShopView(
        items,
        preview_id=item.id,
        card_state=view.card_state,
        member_id=view.member_id,
        page=page_n,
    )
    file = _seal_preview_file(item.id)
    kwargs: dict[str, Any] = {
        "persist": True,
        "content": _seal_shop_content(item, interaction.user.id),
        "embed": None,
        "view": new_view,
        "attachments": [file] if file is not None else [],
    }
    await edit_original(interaction, **kwargs)


async def _refresh(interaction: discord.Interaction, view: CardEditorView) -> None:
    member = interaction.guild.get_member(view.member_id) if interaction.guild else None
    if member is None and isinstance(interaction.user, discord.Member) and interaction.user.id == view.member_id:
        member = interaction.user
    if member is None:
        logger.warning("カード再描画: メンバー取得失敗 code=FP-CARD-02")
        await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-CARD-02"))
        return
    try:
        png = await render_for_member(
            member,
            games=view.state.get("games") or "",
            activity=view.state.get("activity") or "",
            blurb=view.state.get("blurb") or "",
            bg_id=view.state["bg_id"],
            frame_id=view.state["frame_id"],
            seal_ids=view.state["seal_ids"],
            shoulder_ids=view.state["shoulder_ids"],
        )
    except Exception:
        logger.exception("プロフィールカード再描画失敗 code=FP-CARD-RENDER-02")
        await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-CARD-RENDER-02"))
        return
    price = 0 if not view.state.get("created") else int(cfg.FANPOINT_CARD_REGEN_PRICE)
    file = discord.File(io.BytesIO(png), filename="profile_card.png")
    new_view = CardEditorView(member, view.state)
    await edit_original(
        interaction,
        persist=True,
        content=msg.MSG_CARD_EDITOR.format(
            price=price,
            max_field=max(
                cfg.FANPOINT_CARD_GAMES_MAX,
                cfg.FANPOINT_CARD_ACTIVITY_MAX,
                cfg.FANPOINT_CARD_BLURB_MAX,
            ),
        ),
        embed=None,
        attachments=[file],
        view=new_view,
    )


class _BgSelect(discord.ui.Select["CardEditorView"]):
    def __init__(self, state: dict[str, Any]) -> None:
        opts = []
        for bid, meta in card.iter_backgrounds()[:25]:
            label = meta[0]
            opts.append(
                discord.SelectOption(label=label[:100], value=bid, default=bid == state.get("bg_id"))
            )
        super().__init__(
            placeholder=msg.MSG_CARD_BG_PLACEHOLDER,
            options=opts,
            min_values=1,
            max_values=1,
            row=0,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        assert self.view is not None
        self.view.state["bg_id"] = self.values[0]
        await _refresh(interaction, self.view)


class _FrameSelect(discord.ui.Select["CardEditorView"]):
    def __init__(self, state: dict[str, Any]) -> None:
        opts = []
        for fid, (label, _price, _style) in card.iter_frames()[:25]:
            opts.append(
                discord.SelectOption(label=label[:100], value=fid, default=fid == state.get("frame_id"))
            )
        super().__init__(
            placeholder=msg.MSG_CARD_FRAME_PLACEHOLDER,
            options=opts,
            min_values=1,
            max_values=1,
            row=1,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        assert self.view is not None
        self.view.state["frame_id"] = self.values[0]
        await _refresh(interaction, self.view)


class _SealSelect(discord.ui.Select["CardEditorView"]):
    def __init__(self, member: discord.Member, state: dict[str, Any]) -> None:
        store = get_store()
        owned = seal_mod.owned_ids(store.user(member.id))
        # 選択順を維持（set 化しない）
        selected_ids = [str(x) for x in (state.get("seal_ids") or []) if str(x) in owned]
        state["seal_ids"] = selected_ids[: cfg.FANPOINT_CARD_SEAL_MAX]
        selected = set(selected_ids)
        by_id = {s.id: s for s in seal_mod.list_seals() if s.id in owned}
        selected_items: list[seal_mod.SealItem] = []
        for sid in selected_ids:
            item = by_id.get(sid)
            if item is not None:
                selected_items.append(item)
        others = [
            item
            for item in seal_mod.list_seals()
            if item.id in owned and item.id not in selected
        ]
        # 選択中は常に載せ、残り枠で未選択をページ分割（送り用に最大2枠）
        page = int(state.get("seal_page") or 0)
        nav_slots = 0
        pages = 1
        chunk: list[seal_mod.SealItem] = []
        page_n = 0
        for _ in range(2):
            room = max(1, 25 - len(selected_items) - nav_slots)
            chunk, page_n, pages = _catalog_page(others, page, size=room)
            nav_slots = 2 if pages > 1 else 0
        state["seal_page"] = page_n
        opts: list[discord.SelectOption] = []
        for item in selected_items:
            opts.append(
                discord.SelectOption(
                    label=item.label[:100],
                    value=item.id,
                    description=(item.category or "")[:100] or None,
                    default=True,
                )
            )
        for item in chunk:
            opts.append(
                discord.SelectOption(
                    label=item.label[:100],
                    value=item.id,
                    description=(item.category or "")[:100] or None,
                    default=False,
                )
            )
        if pages > 1:
            opts.append(
                discord.SelectOption(
                    label="◀ 前のページ",
                    value=_PAGE_PREV,
                    default=False,
                )
            )
            opts.append(
                discord.SelectOption(
                    label="次のページ ▶",
                    value=_PAGE_NEXT,
                    default=False,
                )
            )
        if not opts:
            # Select は options 必須のためダミー1つ（未所持・操作不可）
            opts = [
                discord.SelectOption(
                    label=msg.MSG_CARD_SEAL_EMPTY_OPT,
                    value="__empty__",
                )
            ]
            super().__init__(
                placeholder=msg.MSG_CARD_SEAL_PLACEHOLDER_EMPTY,
                options=opts,
                min_values=0,
                max_values=1,
                row=2,
                disabled=True,
            )
            return
        # 最大装備＋ページ送り1つを同時に選べるようにする
        max_v = min(len(opts), int(cfg.FANPOINT_CARD_SEAL_MAX) + (1 if pages > 1 else 0))
        ph = msg.MSG_CARD_SEAL_PLACEHOLDER
        if pages > 1:
            ph = f"{ph}（{page_n + 1}/{pages}）"
        super().__init__(
            placeholder=ph[:150],
            options=opts[:25],
            min_values=0,
            max_values=max(1, max_v),
            row=2,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        assert self.view is not None
        raw = list(self.values)
        page = int(self.view.state.get("seal_page") or 0)
        if _PAGE_PREV in raw:
            self.view.state["seal_page"] = max(0, page - 1)
            await _refresh(interaction, self.view)
            return
        if _PAGE_NEXT in raw:
            self.view.state["seal_page"] = page + 1
            await _refresh(interaction, self.view)
            return
        vals = [v for v in raw if v not in ("__empty__", _PAGE_PREV, _PAGE_NEXT)]
        prev = list(self.view.state.get("seal_ids") or [])
        self.view.state["seal_ids"] = _merge_select_order(
            prev, vals, max_n=int(cfg.FANPOINT_CARD_SEAL_MAX)
        )
        await _refresh(interaction, self.view)


class _ShoulderSelect(discord.ui.Select["CardEditorView"]):
    def __init__(self, member: discord.Member, state: dict[str, Any]) -> None:
        store = get_store()
        shop_shoulders.purge_expired(store, member.id, save=True)
        user = store.user(member.id)
        # 常設＋有効な1週間（カードチップは期間中も選べる）
        eligible = shop_shoulders.owned_ids(user) | set(
            shop_shoulders.rental_expires_map(user)
        )
        # 選択順を維持（set→list で並べ替えない）
        selected_ids = [
            int(x) for x in (state.get("shoulder_ids") or []) if int(x) in eligible
        ][: cfg.FANPOINT_CARD_SHOULDER_MAX]
        state["shoulder_ids"] = selected_ids
        selected = set(selected_ids)
        by_id = {
            item.role_id: item
            for item in shop_shoulders.shoulder_items()
            if item.role_id in eligible
        }
        selected_items: list = []
        for rid in selected_ids:
            item = by_id.get(rid)
            if item is not None:
                selected_items.append(item)
        others = [
            item
            for item in shop_shoulders.shoulder_items()
            if item.role_id in eligible and item.role_id not in selected
        ]
        page = int(state.get("shoulder_page") or 0)
        nav_slots = 0
        pages = 1
        chunk = []
        page_n = 0
        for _ in range(2):
            room = max(1, 25 - len(selected_items) - nav_slots)
            chunk, page_n, pages = _catalog_page(others, page, size=room)
            nav_slots = 2 if pages > 1 else 0
        state["shoulder_page"] = page_n
        opts: list[discord.SelectOption] = []
        for item in selected_items:
            opts.append(
                discord.SelectOption(
                    label=item.label[:100],
                    value=str(item.role_id),
                    default=True,
                )
            )
        for item in chunk:
            opts.append(
                discord.SelectOption(
                    label=item.label[:100],
                    value=str(item.role_id),
                    default=False,
                )
            )
        if pages > 1:
            opts.append(
                discord.SelectOption(
                    label="◀ 前のページ",
                    value=_PAGE_PREV,
                    default=False,
                )
            )
            opts.append(
                discord.SelectOption(
                    label="次のページ ▶",
                    value=_PAGE_NEXT,
                    default=False,
                )
            )
        if not opts:
            opts = [
                discord.SelectOption(
                    label=msg.MSG_CARD_SHOULDER_EMPTY_OPT,
                    value="0",
                )
            ]
            super().__init__(
                placeholder=msg.MSG_CARD_SHOULDER_PLACEHOLDER_EMPTY,
                options=opts,
                min_values=0,
                max_values=1,
                row=3,
                disabled=True,
            )
            return
        max_v = min(
            len(opts), int(cfg.FANPOINT_CARD_SHOULDER_MAX) + (1 if pages > 1 else 0)
        )
        ph = msg.MSG_CARD_SHOULDER_PLACEHOLDER
        if pages > 1:
            ph = f"{ph}（{page_n + 1}/{pages}）"
        super().__init__(
            placeholder=ph[:150],
            options=opts[:25],
            min_values=0,
            max_values=max(1, max_v),
            row=3,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        assert self.view is not None
        raw = list(self.values)
        page = int(self.view.state.get("shoulder_page") or 0)
        if _PAGE_PREV in raw:
            self.view.state["shoulder_page"] = max(0, page - 1)
            await _refresh(interaction, self.view)
            return
        if _PAGE_NEXT in raw:
            self.view.state["shoulder_page"] = page + 1
            await _refresh(interaction, self.view)
            return
        ids = [
            int(v)
            for v in raw
            if v not in ("0", _PAGE_PREV, _PAGE_NEXT)
        ]
        prev = [int(x) for x in (self.view.state.get("shoulder_ids") or [])]
        self.view.state["shoulder_ids"] = _merge_select_order(
            prev, ids, max_n=int(cfg.FANPOINT_CARD_SHOULDER_MAX)
        )
        await _refresh(interaction, self.view)


class _IntroButton(discord.ui.Button["CardEditorView"]):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_CARD_BTN_INTRO,
            style=discord.ButtonStyle.secondary,
            row=4,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        assert self.view is not None
        await interaction.response.send_modal(_IntroModal(self.view))


class _IntroModal(discord.ui.Modal):
    def __init__(self, view: CardEditorView) -> None:
        super().__init__(title=msg.MSG_CARD_MODAL_TITLE)
        self.editor = view
        g_max = int(cfg.FANPOINT_CARD_GAMES_MAX)
        a_max = int(cfg.FANPOINT_CARD_ACTIVITY_MAX)
        b_max = int(cfg.FANPOINT_CARD_BLURB_MAX)
        self.games = discord.ui.TextInput(
            label=msg.MSG_CARD_MODAL_GAMES_LABEL.format(max=g_max),
            style=discord.TextStyle.short,
            max_length=g_max,
            required=False,
            default=(view.state.get("games") or "")[:g_max],
            placeholder=msg.MSG_CARD_MODAL_GAMES_PH,
        )
        self.activity = discord.ui.TextInput(
            label=msg.MSG_CARD_MODAL_ACTIVITY_LABEL.format(max=a_max),
            style=discord.TextStyle.short,
            max_length=a_max,
            required=False,
            default=(view.state.get("activity") or "")[:a_max],
            placeholder=msg.MSG_CARD_MODAL_ACTIVITY_PH,
        )
        self.blurb = discord.ui.TextInput(
            label=msg.MSG_CARD_MODAL_BLURB_LABEL.format(max=b_max),
            style=discord.TextStyle.short,
            max_length=b_max,
            required=False,
            default=(view.state.get("blurb") or "")[:b_max],
            placeholder=msg.MSG_CARD_MODAL_BLURB_PH,
        )
        self.add_item(self.games)
        self.add_item(self.activity)
        self.add_item(self.blurb)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        self.editor.state["games"] = str(self.games.value or "")[
            : int(cfg.FANPOINT_CARD_GAMES_MAX)
        ]
        self.editor.state["activity"] = str(self.activity.value or "")[
            : int(cfg.FANPOINT_CARD_ACTIVITY_MAX)
        ]
        self.editor.state["blurb"] = str(self.blurb.value or "")[
            : int(cfg.FANPOINT_CARD_BLURB_MAX)
        ]
        await _refresh(interaction, self.editor)


class _BuySealButton(discord.ui.Button["CardEditorView"]):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_CARD_BTN_BUY_SEAL,
            style=discord.ButtonStyle.primary,
            row=4,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        assert self.view is not None
        await open_seal_shop(
            interaction,
            card_state=self.view.state,
            member_id=self.view.member_id,
            replace=True,
        )


class _BuyShoulderButton(discord.ui.Button["CardEditorView"]):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_CARD_BTN_BUY_SHOULDER,
            style=discord.ButtonStyle.primary,
            row=4,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        assert self.view is not None
        member = interaction.guild.get_member(self.view.member_id) if interaction.guild else None
        if member is None and isinstance(interaction.user, discord.Member):
            member = interaction.user
        if member is None:
            logger.warning("肩書き購入: メンバー取得失敗 code=FP-CARD-02")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-CARD-02"))
            return
        from fanpoint.views import open_shoulder_for_card

        try:
            await open_shoulder_for_card(
                interaction,
                card_state=self.view.state,
                member=member,
            )
        except Exception:
            logger.exception("カードからの肩書き表示に失敗しました code=FP-SHOULDER-UI-01")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-SHOULDER-UI-01"))


class SealShopView(discord.ui.View):
    """シール購入: セレクトでプレビュー、ボタンで確定（§1.2）。"""

    def __init__(
        self,
        items: list[seal_mod.SealItem],
        *,
        preview_id: str,
        card_state: dict[str, Any] | None = None,
        member_id: int | None = None,
        page: int = 0,
    ) -> None:
        super().__init__(timeout=600)
        self.items = items
        self.preview_id = preview_id
        self.card_state = card_state
        self.member_id = member_id
        chunk, page_n, pages = _catalog_page(items, page)
        self.page = page_n
        self.add_item(
            _SealShopSelect(
                chunk,
                preview_id=preview_id,
                page=page_n,
                pages=pages,
            )
        )
        self.add_item(_SealShopConfirmButton())
        if card_state is not None and member_id is not None:
            self.add_item(_SealShopBackButton())
        if pages > 1:
            self.add_item(
                _SealShopPageButton(delta=-1, page=page_n, pages=pages)
            )
            self.add_item(
                _SealShopPageButton(delta=1, page=page_n, pages=pages)
            )


class _SealShopSelect(discord.ui.Select["SealShopView"]):
    def __init__(
        self,
        items: list[seal_mod.SealItem],
        *,
        preview_id: str,
        page: int = 0,
        pages: int = 1,
    ) -> None:
        opts = [
            discord.SelectOption(
                label=f"{it.label}（{it.price} Pt）"[:100],
                value=it.id,
                description=(it.category or "")[:100] or None,
                default=it.id == preview_id,
            )
            for it in items
        ]
        ph = msg.MSG_CARD_BUY_SEAL_PLACEHOLDER
        if pages > 1:
            ph = f"{ph}（{page + 1}/{pages}）"
        super().__init__(
            placeholder=ph[:150],
            options=opts,
            min_values=1,
            max_values=1,
            row=0,
            custom_id=CUSTOM_SEAL_SHOP_SELECT,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        assert self.view is not None
        self.view.preview_id = self.values[0]
        if _seal_preview_file(self.view.preview_id) is None:
            logger.warning("シールプレビュー失敗 id=%s code=FP-SEAL-PREV-01", self.view.preview_id)
            await send_ephemeral(interaction, msg.MSG_CARD_SEAL_PREVIEW_FAIL)
            return
        await _refresh_seal_shop(interaction, self.view)


class _SealShopPageButton(discord.ui.Button["SealShopView"]):
    def __init__(self, *, delta: int, page: int, pages: int) -> None:
        going_prev = delta < 0
        super().__init__(
            label=msg.MSG_BTN_PET_PREV if going_prev else msg.MSG_BTN_PET_NEXT,
            style=discord.ButtonStyle.secondary,
            row=2,
            custom_id=CUSTOM_SEAL_SHOP_PREV if going_prev else CUSTOM_SEAL_SHOP_NEXT,
            disabled=(page <= 0) if going_prev else (page >= pages - 1),
        )
        self.delta = delta
        self.page = page

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        assert self.view is not None
        await _refresh_seal_shop(
            interaction,
            self.view,
            page=self.page + self.delta,
        )


class _SealShopConfirmButton(discord.ui.Button["SealShopView"]):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_CARD_BTN_SEAL_CONFIRM,
            style=discord.ButtonStyle.success,
            row=1,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        assert self.view is not None
        sid = self.view.preview_id
        if not sid:
            await send_ephemeral(interaction, msg.MSG_CARD_SEAL_NEED_PREVIEW)
            return
        store = get_store()
        ok, code = seal_mod.buy_seal(store, interaction.user.id, sid)
        if not ok:
            if code == "no_pts":
                await send_ephemeral(interaction, msg.MSG_CARD_NO_PTS)
            elif code == "owned":
                await send_ephemeral(interaction, msg.MSG_CARD_SEAL_OWNED)
            elif code == "gift_only":
                await send_ephemeral(interaction, msg.MSG_CARD_SEAL_GIFT_ONLY)
            else:
                logger.warning("シール購入失敗 code=%s seal=%s code=FP-CARD-SEAL-01", code, sid)
                await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-CARD-SEAL-01"))
            return
        item = seal_mod.get_seal(sid)
        if self.view.card_state is not None:
            seals = list(self.view.card_state.get("seal_ids") or [])
            if sid not in seals and len(seals) < int(cfg.FANPOINT_CARD_SEAL_MAX):
                seals.append(sid)
                self.view.card_state["seal_ids"] = seals
        await send_ephemeral(
            interaction,
            msg.MSG_CARD_SEAL_BOUGHT.format(
                label=item.label if item else sid,
                price=item.price if item else 0,
            ),
            persist=True,
        )
        # 購入 UI（コンポーネント付きメッセージ）を残り一覧へ更新／カードへ復帰
        remain = _seal_shop_items(interaction.user.id)
        if remain:
            self.view.preview_id = remain[0].id
            await _refresh_seal_shop(interaction, self.view)
        elif self.view.card_state is not None and self.view.member_id is not None:
            await restore_card_editor(
                interaction,
                member_id=self.view.member_id,
                state=self.view.card_state,
            )
        else:
            await edit_original(
                interaction,
                persist=True,
                content=msg.MSG_CARD_SEAL_ALL_OWNED,
                attachments=[],
                view=None,
            )


class _SealShopBackButton(discord.ui.Button["SealShopView"]):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_CARD_BTN_BACK,
            style=discord.ButtonStyle.secondary,
            row=1,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        assert self.view is not None
        if self.view.card_state is None or self.view.member_id is None:
            return
        await restore_card_editor(
            interaction,
            member_id=self.view.member_id,
            state=self.view.card_state,
        )


class _PostButton(discord.ui.Button["CardEditorView"]):
    """プレビュー確定＝自己紹介CHへ投稿（保存のみは置かない）。"""

    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_CARD_BTN_POST,
            style=discord.ButtonStyle.success,
            row=4,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        assert self.view is not None
        member = interaction.guild.get_member(self.view.member_id) if interaction.guild else None
        if member is None and isinstance(interaction.user, discord.Member):
            member = interaction.user
        if member is None:
            logger.warning("カード投稿: メンバー取得失敗 code=FP-CARD-03")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-CARD-03"))
            return
        ch_id = cfg.FANPOINT_CARD_CHANNEL_ID
        channel = interaction.guild.get_channel(ch_id) if interaction.guild and ch_id else None
        if channel is None or not isinstance(channel, discord.TextChannel):
            logger.warning("自己紹介CH未設定または取得失敗 ch=%s code=FP-CARD-CH-01", ch_id)
            await send_ephemeral(interaction, msg.MSG_CARD_NO_CHANNEL)
            return
        if not await ensure_channel_perms(
            interaction,
            channel,
            *SEND_FILE,
            code="FP-CARD-PERM-01",
            audience="user",
        ):
            return
        store = get_store()
        ok, _code = card.confirm_and_save(
            store,
            member.id,
            games=self.view.state.get("games") or "",
            activity=self.view.state.get("activity") or "",
            blurb=self.view.state.get("blurb") or "",
            bg_id=self.view.state.get("bg_id") or card.BG_NONE,
            frame_id=self.view.state.get("frame_id") or card.FRAME_NONE,
            seal_ids=list(self.view.state.get("seal_ids") or []),
            shoulder_ids=list(self.view.state.get("shoulder_ids") or []),
        )
        if not ok:
            await send_ephemeral(interaction, msg.MSG_CARD_NO_PTS)
            return
        self.view.state["created"] = True
        try:
            png = await render_for_member(
                member,
                games=self.view.state.get("games") or "",
                activity=self.view.state.get("activity") or "",
                blurb=self.view.state.get("blurb") or "",
                bg_id=self.view.state["bg_id"],
                frame_id=self.view.state["frame_id"],
                seal_ids=self.view.state["seal_ids"],
                shoulder_ids=self.view.state["shoulder_ids"],
            )
        except Exception:
            logger.exception("投稿前描画失敗 code=FP-CARD-RENDER-03")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-CARD-RENDER-03"))
            return
        try:
            await channel.send(
                content=msg.MSG_CARD_POST.format(mention=member.mention),
                file=discord.File(io.BytesIO(png), filename="profile_card.png"),
                allowed_mentions=discord.AllowedMentions(
                    everyone=False, users=True, roles=False
                ),
            )
        except Exception:
            logger.exception("自己紹介CH投稿失敗 code=FP-CARD-POST-01")
            await send_ephemeral(interaction, msg.MSG_ERR_GENERIC.format(code="FP-CARD-POST-01"))
            return
        await send_ephemeral(interaction, msg.MSG_CARD_POST_OK, persist=True)
