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
    intro: str,
    bg_id: str,
    frame_id: str,
    seal_ids: list[str],
    shoulder_ids: list[int],
) -> bytes:
    av = await _avatar_bytes(member)
    return card.render_profile_card(
        display_name=member.display_name,
        intro=intro,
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
        self.add_item(_PostButton())


def _state_from_user(user: dict[str, Any]) -> dict[str, Any]:
    c = card.ensure_card(user)
    return {
        "intro": str(c.get("intro") or ""),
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
            intro=state["intro"],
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
        content=msg.MSG_CARD_EDITOR.format(price=price, max_intro=cfg.FANPOINT_CARD_INTRO_MAX),
        file=file,
        view=view,
        persist=True,
    )


def _seal_shop_items(user_id: int) -> list[seal_mod.SealItem]:
    store = get_store()
    owned = seal_mod.owned_ids(store.user(user_id))
    return [s for s in seal_mod.list_buyable_seals() if s.id not in owned][:25]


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
    theme_bit = f"（{item.theme}）" if item.theme else ""
    return msg.MSG_CARD_BUY_SEAL_HINT.format(
        label=item.label,
        theme_bit=theme_bit,
        price=item.price,
        total=total,
    )


async def open_seal_shop(interaction: discord.Interaction) -> None:
    """未所持シールのプレビュー＋購入 UI（gift_only 除外・§1.2）。"""
    unowned = _seal_shop_items(interaction.user.id)
    if not unowned:
        await send_ephemeral(interaction, msg.MSG_CARD_SEAL_ALL_OWNED)
        return
    preview = unowned[0]
    view = SealShopView(unowned, preview_id=preview.id)
    file = _seal_preview_file(preview.id)
    kwargs: dict[str, Any] = {
        "content": _seal_shop_content(preview, interaction.user.id),
        "view": view,
        "persist": True,
    }
    if file is not None:
        kwargs["file"] = file
    await send_ephemeral(interaction, **kwargs)


async def _refresh_seal_shop(interaction: discord.Interaction, view: "SealShopView") -> None:
    items = _seal_shop_items(interaction.user.id)
    if not items:
        await edit_original(
            interaction,
            persist=True,
            content=msg.MSG_CARD_SEAL_ALL_OWNED,
            attachments=[],
            view=None,
        )
        return
    preview_id = view.preview_id if any(s.id == view.preview_id for s in items) else items[0].id
    item = next((s for s in items if s.id == preview_id), items[0])
    new_view = SealShopView(items, preview_id=item.id)
    file = _seal_preview_file(item.id)
    kwargs: dict[str, Any] = {
        "persist": True,
        "content": _seal_shop_content(item, interaction.user.id),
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
            intro=view.state["intro"],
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
        content=msg.MSG_CARD_EDITOR.format(price=price, max_intro=cfg.FANPOINT_CARD_INTRO_MAX),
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
        selected = set(state.get("seal_ids") or [])
        opts: list[discord.SelectOption] = []
        # 所持分を優先（gift_only 付与分がカタログ末尾でも落ちないように）
        owned_items = [s for s in seal_mod.list_seals() if s.id in owned][:25]
        for item in owned_items:
            opts.append(
                discord.SelectOption(
                    label=item.label[:100],
                    value=item.id,
                    description=(item.theme or "")[:100] or None,
                    default=item.id in selected,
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
        max_v = min(cfg.FANPOINT_CARD_SEAL_MAX, len(opts))
        super().__init__(
            placeholder=msg.MSG_CARD_SEAL_PLACEHOLDER,
            options=opts,
            min_values=0,
            max_values=max_v,
            row=2,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        assert self.view is not None
        vals = [v for v in self.values if v != "__empty__"]
        self.view.state["seal_ids"] = vals[: cfg.FANPOINT_CARD_SEAL_MAX]
        await _refresh(interaction, self.view)


class _ShoulderSelect(discord.ui.Select["CardEditorView"]):
    def __init__(self, member: discord.Member, state: dict[str, Any]) -> None:
        store = get_store()
        owned = shop_shoulders.owned_ids(store.user(member.id))
        selected = {int(x) for x in (state.get("shoulder_ids") or [])}
        opts: list[discord.SelectOption] = []
        for item in shop_shoulders.shoulder_items():
            if item.role_id not in owned:
                continue
            opts.append(
                discord.SelectOption(
                    label=item.label[:100],
                    value=str(item.role_id),
                    default=item.role_id in selected,
                )
            )
            if len(opts) >= 25:
                break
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
        max_v = min(cfg.FANPOINT_CARD_SHOULDER_MAX, len(opts))
        super().__init__(
            placeholder=msg.MSG_CARD_SHOULDER_PLACEHOLDER,
            options=opts,
            min_values=0,
            max_values=max_v,
            row=3,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        assert self.view is not None
        ids = [int(v) for v in self.values if v != "0"]
        self.view.state["shoulder_ids"] = ids[: cfg.FANPOINT_CARD_SHOULDER_MAX]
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
        max_intro = int(cfg.FANPOINT_CARD_INTRO_MAX)
        self.intro = discord.ui.TextInput(
            label=msg.MSG_CARD_MODAL_LABEL.format(max_intro=max_intro),
            style=discord.TextStyle.paragraph,
            max_length=max_intro,
            required=False,
            default=(view.state.get("intro") or "")[:max_intro],
        )
        self.add_item(self.intro)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if not await ack_component(interaction):
            return
        self.editor.state["intro"] = str(self.intro.value or "")[: int(cfg.FANPOINT_CARD_INTRO_MAX)]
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
        await open_seal_shop(interaction)


class SealShopView(discord.ui.View):
    """シール購入: セレクトでプレビュー、ボタンで確定（§1.2）。"""

    def __init__(self, items: list[seal_mod.SealItem], *, preview_id: str) -> None:
        super().__init__(timeout=600)
        self.items = items
        self.preview_id = preview_id
        self.add_item(_SealShopSelect(items, preview_id=preview_id))
        self.add_item(_SealShopConfirmButton())


class _SealShopSelect(discord.ui.Select["SealShopView"]):
    def __init__(self, items: list[seal_mod.SealItem], *, preview_id: str) -> None:
        opts = [
            discord.SelectOption(
                label=f"{it.label}（{it.price} Pt）"[:100],
                value=it.id,
                description=(it.theme or "")[:100] or None,
                default=it.id == preview_id,
            )
            for it in items
        ]
        super().__init__(
            placeholder=msg.MSG_CARD_BUY_SEAL_PLACEHOLDER,
            options=opts,
            min_values=1,
            max_values=1,
            row=0,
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
        await send_ephemeral(
            interaction,
            msg.MSG_CARD_SEAL_BOUGHT.format(label=item.label if item else sid, price=item.price if item else 0),
            persist=True,
        )
        # 購入 UI（コンポーネント付きメッセージ）を残り一覧へ更新
        remain = _seal_shop_items(interaction.user.id)
        if remain:
            self.view.preview_id = remain[0].id
            await _refresh_seal_shop(interaction, self.view)
        else:
            await edit_original(
                interaction,
                persist=True,
                content=msg.MSG_CARD_SEAL_ALL_OWNED,
                attachments=[],
                view=None,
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
            intro=self.view.state.get("intro") or "",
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
                intro=self.view.state["intro"],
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
