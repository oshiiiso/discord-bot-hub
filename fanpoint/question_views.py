"""質問箱パネル・スタッフ操作 View。"""

from __future__ import annotations

import discord

from bot_perms import SEND_TEXT, ensure_channel_perms
from fanpoint import config as cfg
from fanpoint import messages as msg
from fanpoint import questions
from fanpoint.points import balance
from fanpoint.storage import get_store
from logging_config import get_logger
from config import MSG_WORKING
from replies import defer_component_ephemeral, defer_ephemeral, edit_original, send_ephemeral

logger = get_logger(__name__)

CUSTOM_QUESTION_ASK = "fanpoint:q:ask"
CUSTOM_QUESTION_STREAM = "fanpoint:q:stream"
CUSTOM_QUESTION_LETTER = "fanpoint:q:letter"
CUSTOM_QUESTION_COLLAB = "fanpoint:q:collab"
CUSTOM_QUESTION_INQUIRY = "fanpoint:q:inquiry"
CUSTOM_QUESTION_ANSWER = "fanpoint:q:answer"
CUSTOM_QUESTION_REJECT = "fanpoint:q:reject"


def _excluded(member: discord.Member | discord.User | None) -> bool:
    if member is None or getattr(member, "bot", False):
        return True
    if not isinstance(member, discord.Member):
        return False
    return bool({r.id for r in member.roles} & cfg.FANPOINT_EXCLUDE_ROLE_IDS)


def question_public_mention() -> str:
    cid = cfg.FANPOINT_QUESTION_PUBLIC_CHANNEL_ID
    if cid:
        return f"<#{int(cid)}>"
    return "公開回答チャンネル"


def question_inbox_mention() -> str:
    cid = cfg.FANPOINT_QUESTION_CHANNEL_ID
    if cid:
        return f"<#{int(cid)}>"
    return "質問箱チャンネル"


def _question_cd_line() -> str:
    cd = int(cfg.FANPOINT_QUESTION_COOLDOWN_SECONDS)
    if cd < 60:
        return msg.MSG_QUESTION_PANEL_CD_SEC.format(seconds=cd)
    if cd < 3600:
        return msg.MSG_QUESTION_PANEL_CD_MIN.format(minutes=max(1, (cd + 59) // 60))
    return msg.MSG_QUESTION_PANEL_CD_HOUR.format(hours=max(1, (cd + 3599) // 3600))


def build_question_panel_header() -> str:
    return msg.MSG_QUESTION_PANEL_HEADER


def build_question_panel_paid() -> str:
    return msg.MSG_QUESTION_PANEL_SECTION_PAID.format(
        cost=int(cfg.FANPOINT_QUESTION_COST),
        stream_cost=int(cfg.FANPOINT_STREAM_REQUEST_COST),
        public_channel=question_public_mention(),
    )


def build_question_panel_free() -> str:
    return msg.MSG_QUESTION_PANEL_SECTION_FREE.format(
        letter_day=int(cfg.FANPOINT_LETTER_DAY_MAX),
        collab_day=int(cfg.FANPOINT_COLLAB_DAY_MAX),
    )


def build_question_panel_inquiry() -> str:
    return msg.MSG_QUESTION_PANEL_SECTION_INQUIRY.format(
        inquiry_day=int(cfg.FANPOINT_INQUIRY_DAY_MAX),
    )


def build_question_panel_rules() -> str:
    return msg.MSG_QUESTION_PANEL_SECTION_RULES.format(cd_line=_question_cd_line())


def build_question_panel_text() -> str:
    """全文（ログ・プレビュー用）。LayoutView はセクション分割を使う。"""
    return "\n\n".join(
        (
            build_question_panel_header(),
            build_question_panel_paid(),
            build_question_panel_free(),
            build_question_panel_inquiry(),
            build_question_panel_rules(),
        )
    )


def _member_label_from(
    guild: discord.Guild | None,
    user_id: int,
    *,
    fallback: discord.abc.User | discord.Member | None = None,
) -> str:
    member = guild.get_member(user_id) if guild is not None else None
    if member is not None:
        return questions.member_label(member.display_name, user_id)
    if fallback is not None and int(getattr(fallback, "id", 0) or 0) == int(user_id):
        name = getattr(fallback, "display_name", None) or getattr(fallback, "name", None)
        return questions.member_label(str(name or ""), user_id)
    return questions.member_label(None, user_id)


def _clean_body(text: str) -> str:
    return "\n".join(line.rstrip() for line in str(text or "").strip().splitlines())


class QuestionPanelView(discord.ui.LayoutView):
    """おしーそへ送る CH 用パネル（永続）。交換所と同様に文言とボタンを交互配置。"""

    def __init__(self) -> None:
        super().__init__(timeout=None)
        self.add_item(discord.ui.TextDisplay(build_question_panel_header()))
        self.add_item(discord.ui.Separator(spacing=discord.SeparatorSpacing.large))
        self.add_item(discord.ui.TextDisplay(build_question_panel_paid()))
        self.add_item(
            discord.ui.ActionRow(
                _SendKindButton(
                    kind=cfg.QUESTION_KIND_QUESTION,
                    label=msg.MSG_BTN_QUESTION_ASK.format(
                        price=int(cfg.FANPOINT_QUESTION_COST)
                    )[:80],
                    custom_id=CUSTOM_QUESTION_ASK,
                    style=discord.ButtonStyle.primary,
                    emoji="📮",
                ),
                _SendKindButton(
                    kind=cfg.QUESTION_KIND_STREAM,
                    label=msg.MSG_BTN_QUESTION_STREAM.format(
                        price=int(cfg.FANPOINT_STREAM_REQUEST_COST)
                    )[:80],
                    custom_id=CUSTOM_QUESTION_STREAM,
                    style=discord.ButtonStyle.primary,
                    emoji="🎮",
                ),
            )
        )
        self.add_item(discord.ui.Separator(spacing=discord.SeparatorSpacing.large))
        self.add_item(discord.ui.TextDisplay(build_question_panel_free()))
        self.add_item(
            discord.ui.ActionRow(
                _SendKindButton(
                    kind=cfg.QUESTION_KIND_LETTER,
                    label=msg.MSG_BTN_QUESTION_LETTER[:80],
                    custom_id=CUSTOM_QUESTION_LETTER,
                    style=discord.ButtonStyle.success,
                    emoji="💌",
                ),
                _SendKindButton(
                    kind=cfg.QUESTION_KIND_COLLAB,
                    label=msg.MSG_BTN_QUESTION_COLLAB[:80],
                    custom_id=CUSTOM_QUESTION_COLLAB,
                    style=discord.ButtonStyle.success,
                    emoji="🤝",
                ),
            )
        )
        self.add_item(discord.ui.Separator(spacing=discord.SeparatorSpacing.large))
        self.add_item(discord.ui.TextDisplay(build_question_panel_inquiry()))
        self.add_item(
            discord.ui.ActionRow(
                _SendKindButton(
                    kind=cfg.QUESTION_KIND_INQUIRY,
                    label=msg.MSG_BTN_QUESTION_INQUIRY[:80],
                    custom_id=CUSTOM_QUESTION_INQUIRY,
                    style=discord.ButtonStyle.secondary,
                    emoji="📨",
                ),
            )
        )
        self.add_item(discord.ui.Separator(spacing=discord.SeparatorSpacing.large))
        self.add_item(discord.ui.TextDisplay(build_question_panel_rules()))


class StaffQuestionView(discord.ui.View):
    """スタッフCHの回答／却下（永続）。"""

    def __init__(self) -> None:
        super().__init__(timeout=None)
        self.add_item(_QuestionAnswerButton())
        self.add_item(_QuestionRejectButton())


class _SendKindButton(discord.ui.Button):
    def __init__(
        self,
        *,
        kind: str,
        label: str,
        custom_id: str,
        style: discord.ButtonStyle,
        emoji: str,
    ) -> None:
        super().__init__(label=label, style=style, emoji=emoji, custom_id=custom_id)
        self._kind = kind

    async def callback(self, interaction: discord.Interaction) -> None:
        if _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_QUESTION_EXCLUDED)
            return
        await interaction.response.send_modal(_AskModal(kind=self._kind))


def _ask_modal_body_copy(kind: str) -> tuple[str, str, str]:
    """種類ごとの本文ラベル／説明／プレースホルダー。"""
    if kind == cfg.QUESTION_KIND_STREAM:
        return (
            msg.MSG_QUESTION_MODAL_STREAM_BODY,
            msg.MSG_QUESTION_MODAL_STREAM_BODY_DESC,
            msg.MSG_QUESTION_MODAL_STREAM_BODY_PH,
        )
    if kind == cfg.QUESTION_KIND_LETTER:
        return (
            msg.MSG_QUESTION_MODAL_LETTER_BODY,
            msg.MSG_QUESTION_MODAL_LETTER_BODY_DESC,
            msg.MSG_QUESTION_MODAL_LETTER_BODY_PH,
        )
    if kind == cfg.QUESTION_KIND_COLLAB:
        return (
            msg.MSG_QUESTION_MODAL_COLLAB_BODY,
            msg.MSG_QUESTION_MODAL_COLLAB_BODY_DESC,
            msg.MSG_QUESTION_MODAL_COLLAB_BODY_PH,
        )
    if kind == cfg.QUESTION_KIND_INQUIRY:
        return (
            msg.MSG_QUESTION_MODAL_INQUIRY_BODY,
            msg.MSG_QUESTION_MODAL_INQUIRY_BODY_DESC,
            msg.MSG_QUESTION_MODAL_INQUIRY_BODY_PH,
        )
    return (
        msg.MSG_QUESTION_MODAL_BODY,
        msg.MSG_QUESTION_MODAL_BODY_DESC,
        msg.MSG_QUESTION_MODAL_BODY_PH,
    )


class _AskModal(discord.ui.Modal):
    def __init__(self, *, kind: str = cfg.QUESTION_KIND_QUESTION) -> None:
        self._kind = str(kind or cfg.QUESTION_KIND_QUESTION)
        title = questions.kind_label(self._kind)
        super().__init__(title=title[:45] or msg.MSG_QUESTION_MODAL_TITLE)
        self.anon_cb: discord.ui.Checkbox | None = None
        if self._kind == cfg.QUESTION_KIND_QUESTION:
            self.anon_cb = discord.ui.Checkbox(default=True)
            self.add_item(
                discord.ui.Label(
                    text=msg.MSG_QUESTION_MODAL_ANON,
                    description=msg.MSG_QUESTION_MODAL_ANON_DESC,
                    component=self.anon_cb,
                )
            )
        body_label, body_desc, body_ph = _ask_modal_body_copy(self._kind)
        self.body_in = discord.ui.TextInput(
            style=discord.TextStyle.paragraph,
            required=True,
            max_length=cfg.FANPOINT_QUESTION_TEXT_MAX,
            placeholder=body_ph,
        )
        self.add_item(
            discord.ui.Label(
                text=body_label,
                description=body_desc,
                component=self.body_in,
            )
        )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        store = get_store()
        anonymous = bool(self.anon_cb.value) if self.anon_cb is not None else False
        member_name = getattr(interaction.user, "display_name", None) or getattr(
            interaction.user, "name", None
        )
        prepared = questions.prepare_submit(
            store,
            interaction.user.id,
            anonymous=anonymous,
            text_raw=str(self.body_in.value or ""),
            excluded=_excluded(interaction.user),
            display_name=None if anonymous else str(member_name or ""),
            kind=self._kind,
        )
        if prepared.status == "excluded":
            await send_ephemeral(interaction, msg.MSG_QUESTION_EXCLUDED)
            return
        if prepared.status == "empty":
            await send_ephemeral(interaction, msg.MSG_QUESTION_EMPTY)
            return
        if prepared.status == "day_cap":
            await send_ephemeral(interaction, msg.MSG_QUESTION_DAY_CAP)
            return
        if prepared.status == "cooldown":
            await send_ephemeral(
                interaction,
                msg.MSG_QUESTION_COOLDOWN.format(
                    left=questions.format_cooldown_left(prepared.cooldown_left),
                ),
            )
            return
        if prepared.status == "insufficient":
            await send_ephemeral(
                interaction,
                msg.MSG_QUESTION_INSUFFICIENT.format(
                    cost=prepared.cost,
                    wallet=prepared.wallet,
                ),
            )
            return
        if prepared.status != "ok":
            await send_ephemeral(
                interaction,
                msg.MSG_QUESTION_FAIL.format(code="FP-Q-ENV-01"),
                persist=True,
            )
            return

        via_dm = questions.uses_oshi_dm(self._kind)
        staff_ch: discord.TextChannel | None = None
        if via_dm:
            if not cfg.FANPOINT_QUESTION_DM_USER_ID:
                await send_ephemeral(
                    interaction,
                    msg.MSG_QUESTION_FAIL.format(code="FP-Q-DM-ENV-01"),
                    persist=True,
                )
                return
        else:
            guild = interaction.guild
            ch = (
                guild.get_channel(cfg.FANPOINT_QUESTION_STAFF_CHANNEL_ID)
                if guild and cfg.FANPOINT_QUESTION_STAFF_CHANNEL_ID
                else None
            )
            if not isinstance(ch, discord.TextChannel):
                await send_ephemeral(
                    interaction,
                    msg.MSG_QUESTION_FAIL.format(code="FP-Q-ENV-01"),
                    persist=True,
                )
                return
            if not await ensure_channel_perms(
                interaction,
                ch,
                *SEND_TEXT,
                code="FP-Q-PERM-03",
                audience="user",
            ):
                return
            staff_ch = ch

        await interaction.response.defer(ephemeral=True)
        committed = questions.commit_submit(
            store,
            interaction.user.id,
            anonymous=prepared.anonymous,
            display_name=prepared.display_name,
            text=prepared.text,
            cost=prepared.cost,
            kind=self._kind,
        )
        if committed.status != "ok" or not committed.question_id:
            await send_ephemeral(
                interaction,
                msg.MSG_QUESTION_INSUFFICIENT.format(
                    cost=prepared.cost,
                    wallet=prepared.wallet,
                ),
            )
            return

        cost_label = (
            msg.MSG_QUESTION_STAFF_COST_FREE
            if committed.cost <= 0
            else msg.MSG_QUESTION_STAFF_COST_PAID.format(cost=committed.cost)
        )
        display = (
            questions.ANON_LABEL
            if committed.anonymous
            else interaction.user.mention
        )
        q_block = questions.letter_question_block(
            display, _clean_body(committed.text), kind=self._kind
        )
        kind_label = questions.kind_label(self._kind)
        kind_emoji = questions.kind_emoji(self._kind)

        if via_dm:
            is_letter = self._kind == cfg.QUESTION_KIND_LETTER
            if is_letter:
                body = msg.MSG_QUESTION_DM_DELIVERED.format(
                    id=committed.question_id,
                    emoji=kind_emoji,
                    kind=kind_label,
                    display=display,
                    user_id=interaction.user.id,
                    question_block=q_block,
                )
                view = None
            else:
                body = msg.MSG_QUESTION_DM_TO_OSHI.format(
                    id=committed.question_id,
                    emoji=kind_emoji,
                    kind=kind_label,
                    display=display,
                    user_id=interaction.user.id,
                    cost_label=cost_label,
                    question_block=q_block,
                )
                view = StaffQuestionView()
            try:
                dest = interaction.client.get_user(
                    int(cfg.FANPOINT_QUESTION_DM_USER_ID)
                ) or await interaction.client.fetch_user(
                    int(cfg.FANPOINT_QUESTION_DM_USER_ID)
                )
                sent = await dest.send(
                    body,
                    view=view,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except (discord.HTTPException, discord.NotFound, discord.Forbidden):
                logger.exception(
                    "おしーそDM配達失敗 kind=%s code=FP-Q-DM-01", self._kind
                )
                questions.refund_submit(store, committed.question_id)
                await send_ephemeral(
                    interaction,
                    msg.MSG_QUESTION_FAIL.format(code="FP-Q-DM-01"),
                    persist=True,
                )
                return
            if is_letter:
                questions.attach_staff_message(
                    store,
                    committed.question_id,
                    sent.id,
                    final_status=questions.STATUS_DELIVERED,
                )
                sent_tpl = msg.MSG_QUESTION_SENT_LETTER
            else:
                questions.attach_staff_message(
                    store, committed.question_id, sent.id
                )
                interaction.client.add_view(view)
                sent_tpl = msg.MSG_QUESTION_SENT_COLLAB
        else:
            assert staff_ch is not None
            staff_text = msg.MSG_QUESTION_STAFF.format(
                id=committed.question_id,
                emoji=kind_emoji,
                kind=kind_label,
                display=display,
                cost_label=cost_label,
                question_block=q_block,
            )
            try:
                sent = await staff_ch.send(
                    staff_text,
                    view=StaffQuestionView(),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except discord.HTTPException:
                logger.exception("質問箱スタッフ投稿失敗 code=FP-Q-STAFF-01")
                questions.refund_submit(store, committed.question_id)
                await send_ephemeral(
                    interaction,
                    msg.MSG_QUESTION_FAIL.format(code="FP-Q-STAFF-01"),
                    persist=True,
                )
                return
            questions.attach_staff_message(store, committed.question_id, sent.id)
            if self._kind == cfg.QUESTION_KIND_INQUIRY:
                sent_tpl = msg.MSG_QUESTION_SENT_INQUIRY
            else:
                sent_tpl = msg.MSG_QUESTION_SENT

        _, wallet = balance(store, interaction.user.id)
        if committed.cost <= 0:
            cost_line = msg.MSG_QUESTION_SENT_FREE
        else:
            cost_line = msg.MSG_QUESTION_SENT_PAID.format(
                cost=committed.cost,
                wallet=wallet,
            )
        if committed.anonymous:
            name_line = msg.MSG_QUESTION_SENT_NAME_ANON
        elif self._kind == cfg.QUESTION_KIND_QUESTION:
            name_line = msg.MSG_QUESTION_SENT_NAME_PUBLIC.format(
                mention=interaction.user.mention
            )
        else:
            name_line = msg.MSG_QUESTION_SENT_NAME_SENDER.format(
                mention=interaction.user.mention
            )
        receipt_body = sent_tpl.format(
            cost_line=cost_line,
            name_line=name_line,
            question_block=q_block,
        )
        dm_ok = await _dm_receipt_to_sender(
            interaction.client,
            interaction.user.id,
            body=receipt_body,
        )
        ephemeral_body = receipt_body
        if not dm_ok:
            ephemeral_body = f"{receipt_body}\n\n{msg.MSG_QUESTION_RECEIPT_DM_MISS}"
        await send_ephemeral(
            interaction,
            ephemeral_body,
            persist=True,
        )


class _AnswerModal(discord.ui.Modal):
    def __init__(
        self,
        question_id: str,
        *,
        question_text: str,
        kind: str | None = None,
    ) -> None:
        super().__init__(title=msg.MSG_QUESTION_MODAL_ANSWER_TITLE)
        self.question_id = question_id
        body = _clean_body(question_text) or "—"
        kind_s = questions.kind_label(kind)
        head = msg.MSG_QUESTION_MODAL_ANSWER_Q.format(kind=kind_s)
        # TextDisplay 合計上限 4000。質問本文は短めだが見出し込みで切る
        content = f"**{head}**\n{body}"
        if len(content) > 3900:
            content = content[:3897] + "…"
        self.add_item(discord.ui.TextDisplay(content=content))
        self.answer_in = discord.ui.TextInput(
            style=discord.TextStyle.paragraph,
            required=True,
            max_length=cfg.FANPOINT_QUESTION_ANSWER_MAX,
            placeholder=msg.MSG_QUESTION_MODAL_ANSWER_PH,
        )
        self.add_item(
            discord.ui.Label(
                text=msg.MSG_QUESTION_MODAL_ANSWER,
                component=self.answer_in,
            )
        )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if not questions.can_answer_user(interaction.user):
            await send_ephemeral(interaction, msg.MSG_QUESTION_PERM)
            return
        store = get_store()
        row = questions.get_question(store, self.question_id)
        if row is None or row.get("status") != questions.STATUS_PENDING:
            await send_ephemeral(interaction, msg.MSG_QUESTION_GONE, persist=True)
            return
        answer = str(self.answer_in.value or "").strip()
        if not answer:
            await send_ephemeral(interaction, msg.MSG_QUESTION_EMPTY)
            return
        guild = interaction.guild
        kind = str(row.get("kind") or cfg.QUESTION_KIND_QUESTION)
        needs_public = kind == cfg.QUESTION_KIND_QUESTION
        public_ch = None
        if needs_public:
            public_ch = (
                guild.get_channel(cfg.FANPOINT_QUESTION_PUBLIC_CHANNEL_ID)
                if guild and cfg.FANPOINT_QUESTION_PUBLIC_CHANNEL_ID
                else None
            )
            if not isinstance(public_ch, discord.TextChannel):
                await send_ephemeral(
                    interaction,
                    msg.MSG_QUESTION_FAIL.format(code="FP-Q-ENV-01"),
                    persist=True,
                )
                return
            if not await ensure_channel_perms(
                interaction,
                public_ch,
                *SEND_TEXT,
                code="FP-Q-PERM-04",
                audience="admin",
            ):
                return
        # 公開投稿の前に担当を再確認（await なし）
        claimed = questions.claim_for_review(store, self.question_id, interaction.user.id)
        if claimed.status == "busy":
            who = _member_label_from(interaction.guild, claimed.holder_id or 0)
            await send_ephemeral(
                interaction, msg.MSG_QUESTION_BUSY.format(who=who), persist=True
            )
            return
        if claimed.status != "ok":
            await send_ephemeral(interaction, msg.MSG_QUESTION_GONE, persist=True)
            return
        if not await defer_ephemeral(interaction):
            return
        q_text = _clean_body(str(row.get("text") or "")) or "—"
        a_text = _clean_body(answer) or "—"
        who = questions.public_from_label(row)
        q_block = questions.letter_question_block(who, q_text, kind=kind)
        a_block = questions.answer_block(a_text)
        pub_id = 0
        if needs_public and isinstance(public_ch, discord.TextChannel):
            public_text = msg.MSG_QUESTION_PUBLIC.format(
                question_block=q_block,
                answer_block=a_block,
                channel=question_inbox_mention(),
            )
            mention_users = not questions.is_anonymous(row)
            try:
                pub = await public_ch.send(
                    public_text,
                    allowed_mentions=discord.AllowedMentions(
                        everyone=False,
                        users=mention_users,
                        roles=False,
                    ),
                )
                pub_id = pub.id
            except discord.HTTPException:
                logger.exception("質問箱公開投稿失敗 code=FP-Q-ANSWER-01")
                await send_ephemeral(
                    interaction,
                    msg.MSG_QUESTION_FAIL.format(code="FP-Q-ANSWER-01"),
                    persist=True,
                )
                return
        updated = questions.mark_answered(
            store,
            self.question_id,
            answer_text=answer,
            answer_by=interaction.user.id,
            public_message_id=pub_id,
        )
        if updated is None:
            # 担当ロック後なら通常起きない。公開が二重にならないよう注意
            await send_ephemeral(interaction, msg.MSG_QUESTION_GONE, persist=True)
            return
        staff_done = msg.MSG_QUESTION_STAFF_ANSWERED.format(
            id=self.question_id,
            emoji=questions.kind_emoji(kind),
            kind=questions.kind_label(kind),
            display=questions.public_display(updated),
            answerer=_member_label_from(
                guild, interaction.user.id, fallback=interaction.user
            ),
            question_block=questions.letter_question_block(
                questions.public_from_label(updated),
                _clean_body(str(updated.get("text") or "")) or "—",
                kind=kind,
            ),
            answer_block=a_block,
        )
        if interaction.message is not None:
            try:
                await interaction.message.edit(
                    content=staff_done,
                    embed=None,
                    view=None,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except Exception as exc:
                from fanpoint.discord_safe import log_message_gone_or_http

                mid = interaction.message.id
                log_message_gone_or_http(
                    logger,
                    exc,
                    gone=f"質問箱回答: 配達メッセージなしのため更新スキップ id={mid}",
                    other=f"質問箱回答メッセージ更新失敗 id={mid}",
                )
        if needs_public:
            await send_ephemeral(interaction, msg.MSG_QUESTION_ANSWER_OK)
            return
        dm_ok = await _dm_answer_to_sender(
            interaction.client,
            int(updated.get("user_id") or 0),
            question_text=str(updated.get("text") or ""),
            answer_text=answer,
        )
        await send_ephemeral(
            interaction,
            msg.MSG_QUESTION_ANSWER_OK_DM
            if dm_ok
            else msg.MSG_QUESTION_ANSWER_OK_DM_FAIL,
        )


class _QuestionAnswerButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_BTN_QUESTION_ANSWER,
            style=discord.ButtonStyle.success,
            custom_id=CUSTOM_QUESTION_ANSWER,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not questions.can_answer_user(interaction.user):
            await send_ephemeral(interaction, msg.MSG_QUESTION_PERM)
            return
        if interaction.message is None:
            await send_ephemeral(interaction, msg.MSG_QUESTION_GONE, persist=True)
            return
        store = get_store()
        row = questions.find_by_staff_message(store, interaction.message.id)
        if row is None or row.get("status") != questions.STATUS_PENDING:
            await send_ephemeral(interaction, msg.MSG_QUESTION_GONE, persist=True)
            return
        claimed = questions.claim_for_review(store, str(row["id"]), interaction.user.id)
        if claimed.status == "busy":
            who = _member_label_from(interaction.guild, claimed.holder_id or 0)
            await send_ephemeral(
                interaction, msg.MSG_QUESTION_BUSY.format(who=who), persist=True
            )
            return
        if claimed.status != "ok":
            await send_ephemeral(interaction, msg.MSG_QUESTION_GONE, persist=True)
            return
        await interaction.response.send_modal(
            _AnswerModal(
                str(row["id"]),
                question_text=str(row.get("text") or ""),
                kind=str(row.get("kind") or "") or None,
            )
        )


class _QuestionRejectButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_BTN_QUESTION_REJECT,
            style=discord.ButtonStyle.danger,
            emoji="⛔",
            custom_id=CUSTOM_QUESTION_REJECT,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not questions.can_answer_user(interaction.user):
            await send_ephemeral(interaction, msg.MSG_QUESTION_PERM)
            return
        store = get_store()
        if interaction.message is None:
            await send_ephemeral(interaction, msg.MSG_QUESTION_GONE, persist=True)
            return
        row = questions.find_by_staff_message(store, interaction.message.id)
        if row is None or row.get("status") != questions.STATUS_PENDING:
            await send_ephemeral(interaction, msg.MSG_QUESTION_GONE, persist=True)
            return
        claimed = questions.claim_for_review(store, str(row["id"]), interaction.user.id)
        if claimed.status == "busy":
            who = _member_label_from(interaction.guild, claimed.holder_id or 0)
            await send_ephemeral(
                interaction, msg.MSG_QUESTION_BUSY.format(who=who), persist=True
            )
            return
        if claimed.status != "ok":
            await send_ephemeral(interaction, msg.MSG_QUESTION_GONE, persist=True)
            return
        if not await defer_component_ephemeral(interaction):
            return
        view = RejectReasonView(
            question_id=str(row["id"]),
            staff_message=interaction.message,
        )
        await send_ephemeral(
            interaction,
            msg.MSG_QUESTION_REJECT_PICK,
            view=view,
            persist=True,
        )


class RejectReasonView(discord.ui.View):
    """却下理由の選択→確定（ephemeral・短寿命）。"""

    def __init__(
        self,
        *,
        question_id: str,
        staff_message: discord.Message,
        prefilled_reason: str | None = None,
        selected_value: str | None = None,
        locked: bool = False,
    ) -> None:
        super().__init__(timeout=300)
        self.question_id = question_id
        self.staff_message = staff_message
        self.reason_text = (prefilled_reason or "").strip()
        self.selected_value = selected_value
        self.locked = locked
        self._rebuild_controls()

    def _rebuild_controls(self) -> None:
        self.clear_items()
        select = _RejectReasonSelect(self, selected_value=self.selected_value)
        select.disabled = self.locked
        self.confirm = _RejectConfirmButton(self)
        if self.locked:
            self.confirm.disabled = True
        else:
            self.confirm.disabled = not bool(self.reason_text)
        self.add_item(select)
        self.add_item(self.confirm)

    def set_reason(self, text: str, *, selected_value: str | None = None) -> None:
        """理由を保持し、セレクトの選択表示ごと付け替える。"""
        if self.locked:
            return
        self.reason_text = text.strip()
        if selected_value is not None:
            self.selected_value = selected_value
        self._rebuild_controls()

    def lock(self) -> None:
        self.locked = True
        self._rebuild_controls()
        self.stop()


class _RejectReasonSelect(discord.ui.Select["RejectReasonView"]):
    def __init__(
        self,
        parent: RejectReasonView,
        *,
        selected_value: str | None = None,
    ) -> None:
        options = [
            discord.SelectOption(
                label=label,
                value=value,
                default=bool(selected_value) and value == selected_value,
            )
            for value, label in questions.REJECT_REASON_CHOICES
        ]
        super().__init__(
            placeholder=msg.MSG_QUESTION_REJECT_SELECT_PH,
            min_values=1,
            max_values=1,
            options=options,
        )
        self.parent_view = parent

    async def callback(self, interaction: discord.Interaction) -> None:
        if self.parent_view.locked:
            await send_ephemeral(interaction, msg.MSG_QUESTION_REJECT_DONE)
            return
        value = self.values[0]
        if value == questions.REJECT_REASON_OTHER:
            await interaction.response.send_modal(
                _RejectOtherModal(self.parent_view)
            )
            return
        label = dict(questions.REJECT_REASON_CHOICES).get(value, value)
        self.parent_view.set_reason(label, selected_value=value)
        await interaction.response.edit_message(
            content=msg.MSG_QUESTION_REJECT_PICK_READY,
            view=self.parent_view,
        )


class _RejectOtherModal(discord.ui.Modal):
    def __init__(self, parent: RejectReasonView) -> None:
        super().__init__(title=msg.MSG_QUESTION_REJECT_OTHER_TITLE)
        self.parent_view = parent
        self.reason_in = discord.ui.TextInput(
            label=msg.MSG_QUESTION_REJECT_OTHER_LABEL,
            style=discord.TextStyle.paragraph,
            required=True,
            max_length=200,
            placeholder=msg.MSG_QUESTION_REJECT_OTHER_PH,
        )
        self.add_item(self.reason_in)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if self.parent_view.locked:
            await send_ephemeral(interaction, msg.MSG_QUESTION_REJECT_DONE)
            return
        text = str(self.reason_in.value or "").strip()
        if not text:
            await send_ephemeral(interaction, msg.MSG_QUESTION_REJECT_OTHER_EMPTY)
            return
        self.parent_view.set_reason(
            text, selected_value=questions.REJECT_REASON_OTHER
        )
        await interaction.response.edit_message(
            content=msg.MSG_QUESTION_REJECT_PICK_READY,
            view=self.parent_view,
        )


class _RejectConfirmButton(discord.ui.Button["RejectReasonView"]):
    def __init__(self, parent: RejectReasonView) -> None:
        super().__init__(
            label=msg.MSG_BTN_QUESTION_REJECT_CONFIRM,
            style=discord.ButtonStyle.danger,
            disabled=True,
        )
        self.parent_view = parent

    async def callback(self, interaction: discord.Interaction) -> None:
        if self.parent_view.locked:
            await send_ephemeral(interaction, msg.MSG_QUESTION_REJECT_DONE)
            return
        if not questions.can_answer_user(interaction.user):
            await send_ephemeral(interaction, msg.MSG_QUESTION_PERM)
            return
        reason = self.parent_view.reason_text.strip()
        if not reason:
            await send_ephemeral(interaction, msg.MSG_QUESTION_REJECT_NEED_REASON)
            return
        # 同じ ephemeral を更新してセレクト／確定を外す（別メッセージを作らない）
        self.parent_view.lock()
        try:
            await interaction.response.edit_message(
                content=MSG_WORKING,
                view=None,
            )
        except discord.HTTPException:
            logger.warning("質問箱却下UIの更新に失敗しました id=%s", self.parent_view.question_id)
            return
        store = get_store()
        qid = self.parent_view.question_id
        updated = questions.mark_rejected(
            store, qid, by=interaction.user.id, reason=reason
        )
        if updated is None:
            await edit_original(
                interaction,
                content=msg.MSG_QUESTION_GONE,
                view=None,
                persist=True,
            )
            return
        cost = int(updated.get("cost_charged") or 0)
        refund_label = (
            msg.MSG_QUESTION_STAFF_REFUND_NONE
            if cost <= 0
            else msg.MSG_QUESTION_STAFF_REFUND_PAID.format(cost=cost)
        )
        guild = interaction.guild
        sender_id = int(updated.get("user_id") or 0)
        q_text = str(updated.get("text") or "")
        rej_kind = str(updated.get("kind") or cfg.QUESTION_KIND_QUESTION)
        staff_done = msg.MSG_QUESTION_STAFF_REJECTED.format(
            id=qid,
            emoji=questions.kind_emoji(rej_kind),
            kind=questions.kind_label(rej_kind),
            display=questions.public_display(updated),
            answerer=_member_label_from(
                guild, interaction.user.id, fallback=interaction.user
            ),
            refund_label=refund_label,
            question_block=questions.letter_question_block(
                questions.public_from_label(updated),
                _clean_body(q_text) or "—",
                kind=rej_kind,
            ),
            reason_block=questions.reason_block(reason),
        )
        try:
            await self.parent_view.staff_message.edit(
                content=staff_done,
                embed=None,
                view=None,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except Exception as exc:
            from fanpoint.discord_safe import log_message_gone_or_http

            mid = self.parent_view.staff_message.id
            log_message_gone_or_http(
                logger,
                exc,
                gone=(
                    f"質問箱却下: 配達メッセージなしのため更新をスキップしました "
                    f"code=FP-Q-REJECT-01 id={mid}"
                ),
                other=(
                    f"質問箱却下メッセージの更新に失敗しました "
                    f"code=FP-Q-REJECT-01 id={mid}"
                ),
            )

        dm_ok = await _dm_reject_reason(
            interaction.client,
            sender_id,
            question_text=q_text,
            reason=reason,
            refunded=cost > 0,
            cost=cost,
        )
        extra = msg.MSG_QUESTION_REJECT_REFUND if cost > 0 else ""
        dm_line = (
            msg.MSG_QUESTION_REJECT_DM_OK
            if dm_ok
            else msg.MSG_QUESTION_REJECT_DM_FAIL
        )
        await edit_original(
            interaction,
            content=msg.MSG_QUESTION_REJECT_OK.format(
                refund_extra=extra, dm_line=dm_line
            ),
            view=None,
        )


async def _dm_receipt_to_sender(
    client: discord.Client,
    user_id: int,
    *,
    body: str,
) -> bool:
    """送信控えDM。失敗しても送信処理自体は成功のまま。"""
    if not user_id:
        return False
    text = f"{msg.MSG_QUESTION_RECEIPT_DM_PREFIX}{body}"
    try:
        user = client.get_user(user_id) or await client.fetch_user(user_id)
        await user.send(text)
        return True
    except discord.HTTPException:
        logger.info("質問箱送信控えDM失敗 user=%s", user_id)
        return False


async def _dm_answer_to_sender(
    client: discord.Client,
    user_id: int,
    *,
    question_text: str,
    answer_text: str,
) -> bool:
    if not user_id:
        return False
    from fanpoint.textfmt import labeled_plain

    body = msg.MSG_QUESTION_ANSWER_DM.format(
        question_block=labeled_plain(
            msg.MSG_QUESTION_ANSWER_DM_SUBJECT,
            _clean_body(question_text) or "—",
        ),
        answer_block=questions.answer_block(_clean_body(answer_text) or "—"),
    )
    try:
        user = client.get_user(user_id) or await client.fetch_user(user_id)
        await user.send(body)
        return True
    except discord.HTTPException:
        logger.info(
            "質問箱回答DM失敗 user=%s",
            user_id,
            exc_info=True,
        )
        return False


async def _dm_reject_reason(
    client: discord.Client,
    user_id: int,
    *,
    question_text: str,
    reason: str,
    refunded: bool,
    cost: int,
) -> bool:
    if not user_id:
        return False
    refund_line = (
        msg.MSG_QUESTION_REJECT_DM_REFUND.format(cost=cost)
        if refunded
        else msg.MSG_QUESTION_REJECT_DM_REFUND_NONE
    )
    from fanpoint.textfmt import labeled_plain

    body = msg.MSG_QUESTION_REJECT_DM.format(
        question_block=labeled_plain(
            msg.MSG_QUESTION_DM_LETTER_TITLE,
            _clean_body(question_text) or "—",
        ),
        reason_block=questions.reason_block(reason),
        refund_line=refund_line,
    )
    try:
        user = client.get_user(user_id) or await client.fetch_user(user_id)
        await user.send(body)
        return True
    except discord.HTTPException:
        logger.info("質問箱却下DM失敗 user=%s", user_id)
        return False
