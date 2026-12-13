"""みんなの作品：募集モーダル・審査 View。"""

from __future__ import annotations

import discord

from bot_perms import SEND_FILE, ensure_channel_perms
from fanpoint import art_submissions as submits
from fanpoint import config as cfg
from fanpoint import messages as msg
from fanpoint import questions
from fanpoint.review_claim import claim_holder_id
from fanpoint.storage import get_store
from fanpoint.textfmt import labeled_plain
from logging_config import get_logger
from config import MSG_WORKING
from replies import defer_component_ephemeral, defer_ephemeral, edit_original, send_ephemeral

logger = get_logger(__name__)

CUSTOM_ART_SUBMIT = "fanpoint:art:submit"
CUSTOM_ART_SUBMIT_ACCEPT = "fanpoint:art:submit:accept"
CUSTOM_ART_SUBMIT_REJECT = "fanpoint:art:submit:reject"
CUSTOM_ART_SUBMIT_ZIP_PREV = "fanpoint:art:submit:zip:prev"
CUSTOM_ART_SUBMIT_ZIP_NEXT = "fanpoint:art:submit:zip:next"
CUSTOM_ART_SUBMIT_ZIP_ACCEPT = "fanpoint:art:submit:zip:accept"
CUSTOM_ART_SUBMIT_ZIP_REJECT = "fanpoint:art:submit:zip:reject"


def _excluded(member: discord.Member | discord.User | None) -> bool:
    if member is None or getattr(member, "bot", False):
        return True
    if not isinstance(member, discord.Member):
        return False
    return bool({r.id for r in member.roles} & cfg.FANPOINT_EXCLUDE_ROLE_IDS)


def _member_label(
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


def _public_sender_label(
    row: dict,
    guild: discord.Guild | None,
    *,
    fallback: discord.abc.User | discord.Member | None = None,
) -> str:
    """審査CH向け公開名。匿名希望なら実名を出さない（質問箱と同型）。"""
    if bool(row.get("anonymous")):
        return msg.MSG_ART_AUTHOR_ANON
    return _member_label(
        guild, int(row.get("user_id") or 0), fallback=fallback
    )


class StaffArtSubmitView(discord.ui.View):
    """単枚審査の採用／却下（永続）。"""

    def __init__(self) -> None:
        super().__init__(timeout=None)
        self.add_item(_AcceptButton())
        self.add_item(_RejectButton())


class StaffZipReviewView(discord.ui.View):
    """zip審査：戻る／次へ／枚ごと採用／却下（永続）。"""

    def __init__(self) -> None:
        super().__init__(timeout=None)
        self.add_item(_ZipPrevButton())
        self.add_item(_ZipNextButton())
        self.add_item(_ZipAcceptButton())
        self.add_item(_ZipRejectButton())


def _zip_file_list_text(row: dict) -> str:
    files = submits.zip_file_items(row)
    idx = submits.zip_review_index(row)
    lines: list[str] = []
    for i, item in enumerate(files):
        name = str(item.get("name") or "image.png")
        decision = str(item.get("decision") or "")
        if decision == "accepted":
            mark = "✅ "
        elif decision == "rejected":
            mark = "❌ "
        else:
            mark = ""
        bullet = "▶" if i == idx else "・"
        lines.append(f"{bullet}{mark}{name}")
    return "\n".join(lines) if lines else "・（なし）"


def build_zip_staff_content(
    row: dict,
    *,
    guild: discord.Guild | None,
    sender_fallback: discord.abc.User | discord.Member | None = None,
) -> str:
    files = submits.zip_file_items(row)
    idx = submits.zip_review_index(row)
    current = str(files[idx].get("name") or "image.png") if files else "—"
    decision = str(files[idx].get("decision") or "") if files else ""
    if decision == "accepted":
        current_icon = msg.MSG_ART_SUBMIT_ZIP_ICON_ACCEPTED
    elif decision == "rejected":
        current_icon = msg.MSG_ART_SUBMIT_ZIP_ICON_REJECTED
    else:
        current_icon = msg.MSG_ART_SUBMIT_ZIP_ICON_NONE
    holder = claim_holder_id(row)
    claimer_line = ""
    if holder:
        claimer_line = (
            msg.MSG_ART_SUBMIT_STAFF_CLAIMER.format(
                who=_member_label(guild, holder)
            )
            + "\n"
        )
    return msg.MSG_ART_SUBMIT_STAFF_ZIP_BODY.format(
        id=row.get("id"),
        sender=_public_sender_label(row, guild, fallback=sender_fallback),
        count=len(files),
        claimer_line=claimer_line,
        file_list=_zip_file_list_text(row),
        current=current,
        current_icon=current_icon,
        index=idx + 1 if files else 0,
    )


async def _edit_zip_staff_message(
    message: discord.Message,
    row: dict,
    *,
    guild: discord.Guild | None,
) -> None:
    files = submits.iter_file_paths(row)
    idx = submits.zip_review_index(row)
    content = build_zip_staff_content(row, guild=guild)
    kwargs: dict = {
        "content": content,
        "view": StaffZipReviewView(),
        "attachments": [],
        "allowed_mentions": discord.AllowedMentions.none(),
    }
    if 0 <= idx < len(files):
        name, path = files[idx]
        try:
            kwargs["attachments"] = [discord.File(path, filename=name)]
        except Exception:
            logger.exception("zip審査プレビュー添付失敗 path=%s", path)
    await message.edit(**kwargs)


class ArtSubmitModal(discord.ui.Modal):
    def __init__(self) -> None:
        super().__init__(title=msg.MSG_ART_SUBMIT_MODAL_TITLE)
        self.anon_cb = discord.ui.Checkbox(default=False)
        self.add_item(
            discord.ui.Label(
                text=msg.MSG_ART_SUBMIT_MODAL_ANON,
                description=msg.MSG_ART_SUBMIT_MODAL_ANON_DESC,
                component=self.anon_cb,
            )
        )
        self.file_up = discord.ui.FileUpload(
            custom_id="fanpoint:art:submit:file",
            min_values=1,
            max_values=1,
            required=True,
        )
        self.title_in = discord.ui.TextInput(
            style=discord.TextStyle.short,
            required=False,
            max_length=int(cfg.FANPOINT_ART_SUBMIT_TITLE_MAX),
            placeholder=msg.MSG_ART_SUBMIT_TITLE_PH,
        )
        self.add_item(
            discord.ui.Label(
                text=msg.MSG_ART_SUBMIT_FILE,
                description=msg.MSG_ART_SUBMIT_FILE_DESC,
                component=self.file_up,
            )
        )
        self.add_item(
            discord.ui.Label(
                text=msg.MSG_ART_SUBMIT_TITLE,
                description=msg.MSG_ART_SUBMIT_TITLE_DESC,
                component=self.title_in,
            )
        )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if _excluded(interaction.user):
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_EXCLUDED)
            return
        attachments = list(self.file_up.values or [])
        if not attachments:
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_NEED_FILE)
            return
        att = attachments[0]
        if not await defer_ephemeral(interaction):
            return
        try:
            raw = await att.read()
        except Exception:
            logger.exception("作品募集添付の読み込み失敗 code=FP-ART-SUBMIT-FILE-01")
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_BAD_FILE, persist=True)
            return

        store = get_store()
        prepared = submits.create_pending(
            store,
            interaction.user.id,
            excluded=_excluded(interaction.user),
            title_raw=str(self.title_in.value or ""),
            filename=att.filename or "upload.bin",
            content_type=att.content_type,
            raw=raw,
            anonymous=bool(self.anon_cb.value),
        )
        if prepared.status == "excluded":
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_EXCLUDED)
            return
        if prepared.status == "cooldown":
            await send_ephemeral(
                interaction,
                msg.MSG_ART_SUBMIT_COOLDOWN.format(
                    left=submits.format_cooldown_left(prepared.cooldown_left),
                ),
            )
            return
        if prepared.status == "empty_title":
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_NEED_TITLE)
            return
        if prepared.status in {"empty_file", "no_images"}:
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_BAD_FILE, persist=True)
            return
        if prepared.status == "no_staff":
            await send_ephemeral(
                interaction,
                msg.MSG_ART_SUBMIT_FAIL.format(code="FP-ART-SUBMIT-ENV-01"),
                persist=True,
            )
            return
        if prepared.status != "ok" or not prepared.submission_id:
            await send_ephemeral(
                interaction,
                msg.MSG_ART_SUBMIT_FAIL.format(code="FP-ART-SUBMIT-01"),
                persist=True,
            )
            return

        row = submits.get_submission(store, prepared.submission_id)
        if row is None:
            await send_ephemeral(
                interaction,
                msg.MSG_ART_SUBMIT_FAIL.format(code="FP-ART-SUBMIT-01"),
                persist=True,
            )
            return

        guild = interaction.guild
        staff_ch = (
            guild.get_channel(cfg.FANPOINT_ART_SUBMIT_STAFF_CHANNEL_ID)
            if guild and cfg.FANPOINT_ART_SUBMIT_STAFF_CHANNEL_ID
            else None
        )
        if not isinstance(staff_ch, discord.TextChannel):
            submits.abort_pending(store, prepared.submission_id)
            await send_ephemeral(
                interaction,
                msg.MSG_ART_SUBMIT_FAIL.format(code="FP-ART-SUBMIT-ENV-01"),
                persist=True,
            )
            return
        if not await ensure_channel_perms(
            interaction,
            staff_ch,
            *SEND_FILE,
            code="FP-ART-SUBMIT-PERM-02",
            audience="user",
        ):
            submits.abort_pending(store, prepared.submission_id)
            return

        if prepared.from_zip:
            staff_text = build_zip_staff_content(
                row, guild=guild, sender_fallback=interaction.user
            )
            staff_view: discord.ui.View = StaffZipReviewView()
            paths = submits.iter_file_paths(row)
            files: list[discord.File] = []
            if paths:
                name, path = paths[0]
                try:
                    files.append(discord.File(path, filename=name))
                except Exception:
                    logger.exception("作品募集プレビュー添付失敗 path=%s", path)
        else:
            staff_text = msg.MSG_ART_SUBMIT_STAFF.format(
                id=prepared.submission_id,
                sender=_public_sender_label(
                    row, guild, fallback=interaction.user
                ),
                count=prepared.image_count,
                title_line=msg.MSG_ART_SUBMIT_STAFF_TITLE.format(title=prepared.title),
            )
            staff_view = StaffArtSubmitView()
            files = []
            for name, path in submits.iter_file_paths(row)[:10]:
                try:
                    files.append(discord.File(path, filename=name))
                except Exception:
                    logger.exception("作品募集プレビュー添付失敗 path=%s", path)

        try:
            send_kwargs: dict = {
                "content": staff_text,
                "view": staff_view,
                "allowed_mentions": discord.AllowedMentions.none(),
            }
            if files:
                send_kwargs["files"] = files
            sent = await staff_ch.send(**send_kwargs)
        except discord.HTTPException:
            logger.exception("作品募集スタッフ投稿失敗 code=FP-ART-SUBMIT-01")
            submits.abort_pending(store, prepared.submission_id)
            await send_ephemeral(
                interaction,
                msg.MSG_ART_SUBMIT_FAIL.format(code="FP-ART-SUBMIT-01"),
                persist=True,
            )
            return

        submits.attach_staff_message(store, prepared.submission_id, sent.id)
        user_title_line = (
            msg.MSG_ART_SUBMIT_SENT_ZIP
            if prepared.from_zip
            else msg.MSG_ART_SUBMIT_SENT_TITLE.format(title=prepared.title)
        )
        visibility_line = (
            msg.MSG_ART_SUBMIT_SENT_ANON
            if prepared.anonymous
            else msg.MSG_ART_SUBMIT_SENT_NAMED
        )
        await send_ephemeral(
            interaction,
            msg.MSG_ART_SUBMIT_SENT.format(
                count=prepared.image_count,
                title_line=f"{user_title_line}\n{visibility_line}",
            ),
            persist=True,
        )


async def _send_busy(
    interaction: discord.Interaction,
    holder_id: int,
    *,
    art: bool = True,
) -> None:
    who = _member_label(interaction.guild, holder_id)
    text = (
        msg.MSG_ART_SUBMIT_BUSY.format(who=who)
        if art
        else msg.MSG_QUESTION_BUSY.format(who=who)
    )
    await send_ephemeral(interaction, text, persist=True)


async def _zip_gate(
    interaction: discord.Interaction,
) -> tuple[object, dict] | None:
    """zip審査ボタン共通。担当ロック→store と pending row。失敗時は ephemeral 済みで None。"""
    if not isinstance(interaction.user, discord.Member) or not submits.can_review_member(
        interaction.user
    ):
        await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_PERM)
        return None
    if interaction.message is None:
        await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_GONE, persist=True)
        return None
    store = get_store()
    row = submits.find_by_staff_message(store, interaction.message.id)
    if (
        row is None
        or row.get("status") != submits.STATUS_PENDING
        or not bool(row.get("from_zip"))
    ):
        await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_GONE, persist=True)
        return None
    # await の前にロック（他スタッフとの競合を潰す）
    claimed = submits.claim_for_review(store, str(row["id"]), interaction.user.id)
    if claimed.status == "busy":
        await _send_busy(interaction, claimed.holder_id)
        return None
    if claimed.status != "ok":
        await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_GONE, persist=True)
        return None
    row = submits.get_submission(store, str(row["id"])) or row
    return store, row


async def _finalize_zip_review(
    interaction: discord.Interaction,
    *,
    store,
    row: dict,
    reject_reason: str | None,
    staff_message: discord.Message | None = None,
    result_via_edit_original: bool = False,
) -> str:
    """確定処理。運営向け結果文を返す。staff_message 未指定なら interaction.message。"""
    sid = str(row["id"])
    sender_id = int(row.get("user_id") or 0)
    accepted_n, rejected_n = submits.zip_decision_counts(row)
    file_list = _zip_file_list_text(row)
    accept_subject = submits.zip_subject_for_decision(row, decision="accepted")
    reject_subject = submits.zip_subject_for_decision(row, decision="rejected")
    sent_names = [
        str(item.get("name") or "").strip()
        for item in submits.zip_file_items(row)
        if str(item.get("name") or "").strip()
    ]
    result = submits.mark_zip_finalized(
        store, sid, by=interaction.user.id, reject_reason=reject_reason
    )
    if result.status == "gone":
        text = msg.MSG_ART_SUBMIT_GONE
        if result_via_edit_original:
            await edit_original(interaction, content=text, view=None, persist=True)
        else:
            await send_ephemeral(interaction, text, persist=True)
        return text
    if result.status == "busy":
        text = msg.MSG_ART_SUBMIT_BUSY.format(
            who=_member_label(interaction.guild, result.holder_id)
        )
        if result_via_edit_original:
            await edit_original(interaction, content=text, view=None, persist=True)
        else:
            await send_ephemeral(interaction, text, persist=True)
        return text
    if result.status != "ok":
        text = msg.MSG_ART_SUBMIT_FAIL.format(code="FP-ART-SUBMIT-ACCEPT-01")
        if result_via_edit_original:
            await edit_original(interaction, content=text, view=None, persist=True)
        else:
            await send_ephemeral(interaction, text, persist=True)
        return text
    guild = interaction.guild
    skip_line = (
        msg.MSG_ART_SUBMIT_STAFF_SKIP.format(skipped=result.skipped)
        if result.skipped
        else ""
    )
    ids_s = ", ".join(f"`{i}`" for i in result.art_ids) or "—"
    if accepted_n == 0 and rejected_n > 0:
        staff_done = msg.MSG_ART_SUBMIT_STAFF_REJECTED.format(
            id=sid,
            sender=_public_sender_label(row, guild),
            reviewer=_member_label(
                guild, interaction.user.id, fallback=interaction.user
            ),
            reason_block=labeled_plain(
                "■却下理由", (reject_reason or "").strip() or "却下"
            ),
        )
    else:
        staff_done = msg.MSG_ART_SUBMIT_STAFF_ZIP_DONE.format(
            id=sid,
            sender=_public_sender_label(row, guild),
            reviewer=_member_label(
                guild, interaction.user.id, fallback=interaction.user
            ),
            accepted=accepted_n,
            rejected=rejected_n,
            ids=ids_s,
            file_list=file_list,
            skip_line=skip_line,
        )
    target = staff_message if staff_message is not None else interaction.message
    if target is not None:
        try:
            await target.edit(
                content=staff_done,
                view=None,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except Exception as exc:
            from fanpoint.discord_safe import log_message_gone_or_http

            log_message_gone_or_http(
                logger,
                exc,
                gone=f"作品募集zip確定: スタッフ投稿なし id={target.id}",
                other=f"作品募集zip確定メッセージ更新失敗 id={target.id}",
            )

    dm_ok = await _dm_zip_result(
        interaction.client,
        sender_id,
        sent_names=sent_names,
        accepted_subject=accept_subject if accepted_n else "",
        rejected_subject=reject_subject if rejected_n else "",
        reject_reason=(reject_reason or "").strip() if rejected_n else "",
        points_granted=int(result.points_granted or 0),
    )
    dm_line = msg.MSG_ART_SUBMIT_DM_OK if dm_ok else msg.MSG_ART_SUBMIT_DM_FAIL
    text = msg.MSG_ART_SUBMIT_ACCEPT_OK.format(
        count=len(result.art_ids),
        dm_line=dm_line,
    )
    if result_via_edit_original:
        await edit_original(interaction, content=text, view=None, persist=True)
    else:
        await send_ephemeral(interaction, text, persist=True)
    return text


class _ZipPrevButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_BTN_ART_SUBMIT_ZIP_PREV,
            style=discord.ButtonStyle.secondary,
            custom_id=CUSTOM_ART_SUBMIT_ZIP_PREV,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        gated = await _zip_gate(interaction)
        if gated is None:
            return
        if not await ack_component_zip(interaction):
            return
        store, row = gated
        idx = submits.zip_review_index(row)
        updated = submits.set_zip_review_index(
            store, str(row["id"]), max(0, idx - 1), by=interaction.user.id
        )
        if updated is None or interaction.message is None:
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_GONE, persist=True)
            return
        try:
            await _edit_zip_staff_message(
                interaction.message, updated, guild=interaction.guild
            )
        except discord.HTTPException:
            logger.exception("zip審査戻る更新失敗 id=%s", row.get("id"))


class _ZipNextButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_BTN_ART_SUBMIT_ZIP_NEXT,
            style=discord.ButtonStyle.secondary,
            custom_id=CUSTOM_ART_SUBMIT_ZIP_NEXT,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        gated = await _zip_gate(interaction)
        if gated is None:
            return
        if not await ack_component_zip(interaction):
            return
        store, row = gated
        files = submits.zip_file_items(row)
        idx = submits.zip_review_index(row)
        nxt = min(len(files) - 1, idx + 1) if files else 0
        updated = submits.set_zip_review_index(
            store, str(row["id"]), nxt, by=interaction.user.id
        )
        if updated is None or interaction.message is None:
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_GONE, persist=True)
            return
        try:
            await _edit_zip_staff_message(
                interaction.message, updated, guild=interaction.guild
            )
        except discord.HTTPException:
            logger.exception("zip審査次へ更新失敗 id=%s", row.get("id"))


class _ZipAcceptButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_BTN_ART_SUBMIT_ACCEPT,
            style=discord.ButtonStyle.success,
            custom_id=CUSTOM_ART_SUBMIT_ZIP_ACCEPT,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        gated = await _zip_gate(interaction)
        if gated is None:
            return
        if not await ack_component_zip(interaction):
            return
        store, row = gated
        updated = submits.set_zip_file_decision(
            store, str(row["id"]), by=interaction.user.id, decision="accepted"
        )
        if updated is None or interaction.message is None:
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_GONE, persist=True)
            return
        if submits.zip_all_decided(updated):
            await _maybe_finish_zip(interaction, store=store, row=updated)
            return
        try:
            await _edit_zip_staff_message(
                interaction.message, updated, guild=interaction.guild
            )
        except discord.HTTPException:
            logger.exception("zip審査採用更新失敗 id=%s", row.get("id"))


class _ZipRejectButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_BTN_ART_SUBMIT_REJECT,
            style=discord.ButtonStyle.danger,
            emoji="⛔",
            custom_id=CUSTOM_ART_SUBMIT_ZIP_REJECT,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        gated = await _zip_gate(interaction)
        if gated is None:
            return
        if not await ack_component_zip(interaction):
            return
        store, row = gated
        updated = submits.set_zip_file_decision(
            store, str(row["id"]), by=interaction.user.id, decision="rejected"
        )
        if updated is None or interaction.message is None:
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_GONE, persist=True)
            return
        if submits.zip_all_decided(updated):
            await _maybe_finish_zip(interaction, store=store, row=updated)
            return
        try:
            await _edit_zip_staff_message(
                interaction.message, updated, guild=interaction.guild
            )
        except discord.HTTPException:
            logger.exception("zip審査却下更新失敗 id=%s", row.get("id"))


async def ack_component_zip(interaction: discord.Interaction) -> bool:
    """公開メッセージを更新する zip ナビ／判定は ack_component。"""
    from replies import ack_component

    return await ack_component(interaction)


async def _maybe_finish_zip(
    interaction: discord.Interaction,
    *,
    store,
    row: dict,
) -> None:
    """全枚決定後。却下があれば理由を聞いてから確定。"""
    _accepted_n, rejected_n = submits.zip_decision_counts(row)
    if rejected_n > 0:
        # 却下セレクトを先に出す（画像の付け替えはしない＝体感を速く）
        view = RejectReasonView(
            submission_id=str(row["id"]),
            staff_message=interaction.message,
            zip_finalize=True,
        )
        await send_ephemeral(
            interaction,
            msg.MSG_ART_SUBMIT_ZIP_REJECT_PICK,
            view=view,
            persist=True,
        )
        if interaction.message is not None:
            try:
                await interaction.message.edit(
                    content=build_zip_staff_content(row, guild=interaction.guild),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except discord.HTTPException:
                pass
        return
    await _finalize_zip_review(
        interaction, store=store, row=row, reject_reason=None
    )


class _AcceptButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_BTN_ART_SUBMIT_ACCEPT,
            style=discord.ButtonStyle.success,
            custom_id=CUSTOM_ART_SUBMIT_ACCEPT,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not isinstance(interaction.user, discord.Member) or not submits.can_review_member(
            interaction.user
        ):
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_PERM)
            return
        if interaction.message is None:
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_GONE, persist=True)
            return
        store = get_store()
        row = submits.find_by_staff_message(store, interaction.message.id)
        if row is None or row.get("status") != submits.STATUS_PENDING:
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_GONE, persist=True)
            return
        if bool(row.get("from_zip")):
            await send_ephemeral(
                interaction,
                "zip は「戻る／次へ」付きのボタンで枚ごとに判定してね",
                persist=True,
            )
            return
        claimed = submits.claim_for_review(store, str(row["id"]), interaction.user.id)
        if claimed.status == "busy":
            await _send_busy(interaction, claimed.holder_id)
            return
        if claimed.status != "ok":
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_GONE, persist=True)
            return
        if not await defer_component_ephemeral(interaction):
            return
        subject = submits.submission_subject_text(row)
        sender_id = int(row.get("user_id") or 0)
        result = submits.mark_accepted(
            store, str(row["id"]), by=interaction.user.id
        )
        if result.status == "gone":
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_GONE, persist=True)
            return
        if result.status == "busy":
            await _send_busy(interaction, result.holder_id)
            return
        if result.status != "ok":
            await send_ephemeral(
                interaction,
                msg.MSG_ART_SUBMIT_FAIL.format(code="FP-ART-SUBMIT-ACCEPT-01"),
                persist=True,
            )
            return
        guild = interaction.guild
        skip_line = (
            msg.MSG_ART_SUBMIT_STAFF_SKIP.format(skipped=result.skipped)
            if result.skipped
            else ""
        )
        ids_s = ", ".join(f"`{i}`" for i in result.art_ids) or "—"
        staff_done = msg.MSG_ART_SUBMIT_STAFF_ACCEPTED.format(
            id=row["id"],
            sender=_public_sender_label(row, guild),
            reviewer=_member_label(
                guild, interaction.user.id, fallback=interaction.user
            ),
            ids=ids_s,
            skip_line=skip_line,
        )
        try:
            # 審査画像は残す（N日後に定期掃除）。ボタンだけ外す
            await interaction.message.edit(
                content=staff_done,
                view=None,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except Exception as exc:
            from fanpoint.discord_safe import log_message_gone_or_http

            log_message_gone_or_http(
                logger,
                exc,
                gone=f"作品募集採用: スタッフ投稿なし id={interaction.message.id}",
                other=f"作品募集採用メッセージ更新失敗 id={interaction.message.id}",
            )
        dm_ok = await _dm_accept(
            interaction.client,
            sender_id,
            subject=subject,
            points_granted=int(result.points_granted or 0),
        )
        dm_line = (
            msg.MSG_ART_SUBMIT_ACCEPT_DM_OK
            if dm_ok
            else msg.MSG_ART_SUBMIT_ACCEPT_DM_FAIL
        )
        await send_ephemeral(
            interaction,
            msg.MSG_ART_SUBMIT_ACCEPT_OK.format(
                count=len(result.art_ids),
                dm_line=dm_line,
            ),
        )


class _RejectButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label=msg.MSG_BTN_ART_SUBMIT_REJECT,
            style=discord.ButtonStyle.danger,
            emoji="⛔",
            custom_id=CUSTOM_ART_SUBMIT_REJECT,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not isinstance(interaction.user, discord.Member) or not submits.can_review_member(
            interaction.user
        ):
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_PERM)
            return
        if interaction.message is None:
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_GONE, persist=True)
            return
        store = get_store()
        row = submits.find_by_staff_message(store, interaction.message.id)
        if row is None or row.get("status") != submits.STATUS_PENDING:
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_GONE, persist=True)
            return
        claimed = submits.claim_for_review(store, str(row["id"]), interaction.user.id)
        if claimed.status == "busy":
            await _send_busy(interaction, claimed.holder_id)
            return
        if claimed.status != "ok":
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_GONE, persist=True)
            return
        if not await defer_component_ephemeral(interaction):
            return
        view = RejectReasonView(
            submission_id=str(row["id"]),
            staff_message=interaction.message,
        )
        await send_ephemeral(
            interaction,
            msg.MSG_ART_SUBMIT_REJECT_PICK,
            view=view,
            persist=True,
        )


class RejectReasonView(discord.ui.View):
    def __init__(
        self,
        *,
        submission_id: str,
        staff_message: discord.Message | None,
        prefilled_reason: str | None = None,
        selected_value: str | None = None,
        locked: bool = False,
        zip_finalize: bool = False,
    ) -> None:
        super().__init__(timeout=300)
        self.submission_id = submission_id
        self.staff_message = staff_message
        self.reason_text = (prefilled_reason or "").strip()
        self.selected_value = selected_value
        self.locked = locked
        self.zip_finalize = zip_finalize
        self._rebuild_controls()

    def _rebuild_controls(self) -> None:
        self.clear_items()
        select = _RejectReasonSelect(self, selected_value=self.selected_value)
        select.disabled = self.locked
        self.confirm = _RejectConfirmButton(self)
        self.confirm.disabled = self.locked or (not bool(self.reason_text))
        self.add_item(select)
        self.add_item(self.confirm)

    def set_reason(self, text: str, *, selected_value: str | None = None) -> None:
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
            for value, label in submits.REJECT_REASON_CHOICES
        ]
        super().__init__(
            placeholder=msg.MSG_ART_SUBMIT_REJECT_SELECT_PH,
            min_values=1,
            max_values=1,
            options=options,
        )
        self.parent_view = parent

    async def callback(self, interaction: discord.Interaction) -> None:
        if self.parent_view.locked:
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_REJECT_DONE)
            return
        value = self.values[0]
        if value == submits.REJECT_REASON_OTHER:
            await interaction.response.send_modal(
                _RejectOtherModal(self.parent_view)
            )
            return
        label = dict(submits.REJECT_REASON_CHOICES).get(value, value)
        self.parent_view.set_reason(label, selected_value=value)
        await interaction.response.edit_message(
            content=msg.MSG_ART_SUBMIT_REJECT_PICK_READY,
            view=self.parent_view,
        )


class _RejectOtherModal(discord.ui.Modal):
    def __init__(self, parent: RejectReasonView) -> None:
        super().__init__(title=msg.MSG_ART_SUBMIT_REJECT_OTHER_TITLE)
        self.parent_view = parent
        self.reason_in = discord.ui.TextInput(
            label=msg.MSG_ART_SUBMIT_REJECT_OTHER_LABEL,
            style=discord.TextStyle.paragraph,
            required=True,
            max_length=200,
            placeholder=msg.MSG_ART_SUBMIT_REJECT_OTHER_PH,
        )
        self.add_item(self.reason_in)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if self.parent_view.locked:
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_REJECT_DONE)
            return
        text = str(self.reason_in.value or "").strip()
        if not text:
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_REJECT_OTHER_EMPTY)
            return
        self.parent_view.set_reason(
            text, selected_value=submits.REJECT_REASON_OTHER
        )
        await interaction.response.edit_message(
            content=msg.MSG_ART_SUBMIT_REJECT_PICK_READY,
            view=self.parent_view,
        )


class _RejectConfirmButton(discord.ui.Button["RejectReasonView"]):
    def __init__(self, parent: RejectReasonView) -> None:
        super().__init__(
            label=msg.MSG_BTN_ART_SUBMIT_REJECT_CONFIRM,
            style=discord.ButtonStyle.danger,
            disabled=True,
        )
        self.parent_view = parent

    async def callback(self, interaction: discord.Interaction) -> None:
        if self.parent_view.locked:
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_REJECT_DONE)
            return
        if not isinstance(interaction.user, discord.Member) or not submits.can_review_member(
            interaction.user
        ):
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_PERM)
            return
        reason = self.parent_view.reason_text.strip()
        if not reason:
            await send_ephemeral(interaction, msg.MSG_ART_SUBMIT_REJECT_NEED_REASON)
            return
        # 同じ ephemeral を更新してセレクト／確定を外す（別メッセージを作らない）
        self.parent_view.lock()
        try:
            await interaction.response.edit_message(
                content=MSG_WORKING,
                view=None,
            )
        except discord.HTTPException:
            logger.warning("作品募集却下UIの更新に失敗しました id=%s", self.parent_view.submission_id)
            return
        store = get_store()
        sid = self.parent_view.submission_id
        if self.parent_view.zip_finalize:
            row = submits.get_submission(store, sid)
            if row is None or row.get("status") != submits.STATUS_PENDING:
                await edit_original(
                    interaction,
                    content=msg.MSG_ART_SUBMIT_GONE,
                    view=None,
                    persist=True,
                )
                return
            await _finalize_zip_review(
                interaction,
                store=store,
                row=row,
                reject_reason=reason,
                staff_message=self.parent_view.staff_message,
                result_via_edit_original=True,
            )
            return
        updated = submits.mark_rejected(
            store, sid, by=interaction.user.id, reason=reason
        )
        if updated is None:
            await edit_original(
                interaction,
                content=msg.MSG_ART_SUBMIT_GONE,
                view=None,
                persist=True,
            )
            return
        guild = interaction.guild
        sender_id = int(updated.get("user_id") or 0)
        staff_done = msg.MSG_ART_SUBMIT_STAFF_REJECTED.format(
            id=sid,
            sender=_public_sender_label(updated, guild),
            reviewer=_member_label(
                guild, interaction.user.id, fallback=interaction.user
            ),
            reason_block=labeled_plain("■却下理由", reason),
        )
        try:
            # 審査画像は残す（N日後に定期掃除）。ボタンだけ外す
            if self.parent_view.staff_message is not None:
                await self.parent_view.staff_message.edit(
                    content=staff_done,
                    view=None,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
        except Exception as exc:
            from fanpoint.discord_safe import log_message_gone_or_http

            mid = getattr(self.parent_view.staff_message, "id", 0)
            log_message_gone_or_http(
                logger,
                exc,
                gone=(
                    f"作品募集却下: スタッフ投稿なしのため更新をスキップしました "
                    f"code=FP-ART-SUBMIT-REJECT-01 id={mid}"
                ),
                other=(
                    f"作品募集却下メッセージの更新に失敗しました "
                    f"code=FP-ART-SUBMIT-REJECT-01 id={mid}"
                ),
            )

        dm_ok = await _dm_reject(
            interaction.client,
            sender_id,
            reason=reason,
            subject=submits.submission_subject_text(updated),
        )
        dm_line = (
            msg.MSG_ART_SUBMIT_REJECT_DM_OK
            if dm_ok
            else msg.MSG_ART_SUBMIT_REJECT_DM_FAIL
        )
        await edit_original(
            interaction,
            content=msg.MSG_ART_SUBMIT_REJECT_OK.format(dm_line=dm_line),
            view=None,
        )


def _names_block(names: list[str]) -> str:
    cleaned = [n for n in names if n]
    if not cleaned:
        return msg.MSG_ART_SUBMIT_ZIP_DM_NONE
    return "\n".join(f"・{n}" for n in cleaned)


async def _dm_zip_result(
    client: discord.Client,
    user_id: int,
    *,
    sent_names: list[str],
    accepted_subject: str,
    rejected_subject: str,
    reject_reason: str,
    points_granted: int = 0,
) -> bool:
    """zip審査結果を1通のDMにまとめる。"""
    if not user_id:
        return False
    reason_block = ""
    if reject_reason.strip():
        reason_block = (
            "\n"
            + labeled_plain(msg.MSG_ART_SUBMIT_ZIP_DM_REASON, reject_reason.strip())
            + "\n"
        )
    pts_line = (
        msg.MSG_ART_SUBMIT_ZIP_DM_PTS.format(pts=int(points_granted))
        if int(points_granted) > 0
        else ""
    )
    body = msg.MSG_ART_SUBMIT_ZIP_DM.format(
        pts_line=pts_line,
        sent_block=labeled_plain(
            msg.MSG_ART_SUBMIT_ZIP_DM_SENT,
            _names_block(sent_names),
        ),
        accepted_block=labeled_plain(
            msg.MSG_ART_SUBMIT_ZIP_DM_ACCEPTED,
            accepted_subject.strip() or msg.MSG_ART_SUBMIT_ZIP_DM_NONE,
        ),
        rejected_block=labeled_plain(
            msg.MSG_ART_SUBMIT_ZIP_DM_REJECTED,
            rejected_subject.strip() or msg.MSG_ART_SUBMIT_ZIP_DM_NONE,
        ),
        reason_block=reason_block,
    )
    try:
        user = client.get_user(user_id) or await client.fetch_user(user_id)
        await user.send(body)
        return True
    except discord.HTTPException:
        logger.info("作品募集zip結果DM失敗 user=%s", user_id)
        return False


async def _dm_accept(
    client: discord.Client,
    user_id: int,
    *,
    subject: str,
    points_granted: int = 0,
) -> bool:
    if not user_id:
        return False
    pts_line = (
        msg.MSG_ART_SUBMIT_ACCEPT_DM_PTS.format(pts=int(points_granted))
        if int(points_granted) > 0
        else ""
    )
    body = msg.MSG_ART_SUBMIT_ACCEPT_DM.format(
        pts_line=pts_line,
        subject_block=labeled_plain(
            msg.MSG_ART_SUBMIT_ACCEPT_DM_SUBJECT,
            subject,
        ),
    )
    try:
        user = client.get_user(user_id) or await client.fetch_user(user_id)
        await user.send(body)
        return True
    except discord.HTTPException:
        logger.info("作品募集採用DM失敗 user=%s", user_id)
        return False


async def _dm_reject(
    client: discord.Client,
    user_id: int,
    *,
    reason: str,
    subject: str,
) -> bool:
    if not user_id:
        return False
    body = msg.MSG_ART_SUBMIT_REJECT_DM.format(
        subject_block=labeled_plain(
            msg.MSG_ART_SUBMIT_REJECT_DM_SUBJECT,
            subject,
        ),
        reason_block=labeled_plain("■却下理由", reason),
    )
    try:
        user = client.get_user(user_id) or await client.fetch_user(user_id)
        await user.send(body)
        return True
    except discord.HTTPException:
        logger.info("作品募集却下DM失敗 user=%s", user_id)
        return False
