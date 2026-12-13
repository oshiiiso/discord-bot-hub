"""囲い隊ポイント Cog。"""

from __future__ import annotations

import asyncio

import discord
from discord import app_commands
from discord.ext import commands, tasks

from config import GUILD_ID
from fanpoint import config as cfg
from fanpoint import messages as msg
from fanpoint import points
from fanpoint import polls
from fanpoint import ranking
from fanpoint import art_submissions as art_submits
from fanpoint import arts
from fanpoint import pets
from fanpoint import shop_catalog
from fanpoint import shop_colors
from fanpoint import shop_shoulders
from fanpoint.storage import get_store
from fanpoint.timeutil import month_key, now, previous_month_key
from fanpoint.art_submit_views import StaffArtSubmitView, StaffZipReviewView
from fanpoint.question_views import QuestionPanelView, StaffQuestionView
from fanpoint.views import PollVoteView, RankToggleView, ShopPanelView
from bot_perms import (
    SEND_EMBED_PANEL,
    SEND_PANEL,
    SEND_POLL,
    SEND_POLL_EVERYONE,
    ensure_channel_perms,
    ensure_guild_perms,
    log_missing_channel_perms,
)
from hub_permissions import is_feature_admin, is_hub_debug_allowed, is_hub_senior
from logging_config import get_logger
from replies import ack_component, defer_ephemeral, send_ephemeral

logger = get_logger(__name__)


def _is_admin(member: discord.Member) -> bool:
    return is_feature_admin(member, cfg.FANPOINT_ADMIN_ROLE_IDS)


def _is_senior(member: discord.Member) -> bool:
    """削除・個人情報系。HUB 通常管理に加え上位ロール必須（機能別 ADMIN だけでは不可）。"""
    return is_hub_senior(member)


def _excluded(member: discord.Member | discord.User | None) -> bool:
    if member is None or getattr(member, "bot", False):
        return True
    if not isinstance(member, discord.Member):
        return False
    return bool({r.id for r in member.roles} & cfg.FANPOINT_EXCLUDE_ROLE_IDS)


_PURGE_SCOPE_CHOICES = [
    app_commands.Choice(name="users 全ユーザー状態", value="users"),
    app_commands.Choice(name="shop 色・肩書きカタログ", value="shop"),
    app_commands.Choice(name="seals シール全部", value="seals"),
    app_commands.Choice(name="pets ペット画像・所持", value="pets"),
    app_commands.Choice(name="arts 作品画像・所持", value="arts"),
    app_commands.Choice(name="questions 質問箱ストア", value="questions"),
    app_commands.Choice(name="art_submits 作品募集キュー", value="art_submits"),
    app_commands.Choice(name="polls アンケートプール", value="polls"),
    app_commands.Choice(
        name="all 全スコープ（カタログ・画像・ユーザー含む）",
        value="all",
    ),
]

_RESET_SCOPE_CHOICES = [
    app_commands.Choice(name="monthly_pts 今月Ptだけ", value="monthly_pts"),
    app_commands.Choice(name="total_pts 累計Ptだけ", value="total_pts"),
    app_commands.Choice(name="pts 両方Pt", value="pts"),
    app_commands.Choice(name="pets ペットだけ", value="pets"),
    app_commands.Choice(name="arts 作品だけ", value="arts"),
    app_commands.Choice(name="seals シールだけ", value="seals"),
    app_commands.Choice(name="card カードだけ", value="card"),
    app_commands.Choice(name="collections ペット・作品・シール・カード", value="collections"),
    app_commands.Choice(name="colors 色だけ", value="colors"),
    app_commands.Choice(name="shoulders 肩書きだけ", value="shoulders"),
    app_commands.Choice(name="shop_roles 色・肩書き", value="shop_roles"),
    app_commands.Choice(
        name="all 全部（日次・おみくじ・ガチャ／質問冷却含む）",
        value="all",
    ),
]


def _reset_parts_extra(summary: dict) -> str:
    parts: list[str] = []
    if summary.get("monthly_cleared"):
        parts.append(msg.ADM_RESET_PART_MONTHLY)
    if summary.get("total_cleared"):
        parts.append(msg.ADM_RESET_PART_TOTAL)
    if summary.get("pets_cleared"):
        parts.append(msg.ADM_RESET_PART_PETS)
    if summary.get("arts_cleared"):
        parts.append(msg.ADM_RESET_PART_ARTS)
    if summary.get("seals_cleared"):
        parts.append(msg.ADM_RESET_PART_SEALS)
    if summary.get("card_cleared"):
        parts.append(msg.ADM_RESET_PART_CARD)
    if summary.get("colors_cleared"):
        parts.append(msg.ADM_RESET_PART_COLORS)
    if summary.get("shoulders_cleared"):
        parts.append(msg.ADM_RESET_PART_SHOULDERS)
    if summary.get("omikuji_cleared"):
        parts.append(msg.ADM_RESET_PART_OMIKUJI)
    if summary.get("daily_cleared"):
        parts.append(msg.ADM_RESET_PART_DAILY)
    if summary.get("gacha_cd_cleared"):
        parts.append(msg.ADM_RESET_PART_GACHA_CD)
    if summary.get("question_cd_cleared"):
        parts.append(msg.ADM_RESET_PART_QUESTION_CD)
    if not parts:
        return ""
    return msg.ADM_RESET_PARTS.format(parts="／".join(parts))


def _purge_detail(summary: dict) -> str:
    """purge の件数サマリを管理者向け1ブロックに。"""
    parts = summary.get("parts")
    if summary.get("scope") == "all" and isinstance(parts, dict):
        blocks: list[str] = []
        for name, part in parts.items():
            if not isinstance(part, dict):
                continue
            detail = _purge_detail(part)
            blocks.append(f"[{name}]\n{detail}")
        return "\n".join(blocks) if blocks else "（対象なし）"

    lines: list[str] = []
    key_labels = (
        ("users", "ユーザー"),
        ("users_reset", "リセットしたユーザー"),
        ("catalog_items", "カタログ件数"),
        ("removed", "削除件数"),
        ("seals", "シール"),
        ("entries", "エントリ"),
        ("deleted_entries", "削除エントリ"),
        ("files", "ファイル概数"),
        ("files_removed", "削除ファイル"),
        ("questions", "質問"),
        ("submissions", "募集"),
        ("paths_removed", "提出ディレクトリ"),
        ("pool", "プール"),
        ("pool_removed", "プール削除"),
        ("active", "進行中"),
        ("active_cleared", "進行中クリア"),
    )
    for key, label in key_labels:
        if key in summary and summary[key] is not None:
            lines.append(f"{label}: {summary[key]}")
    if summary.get("error"):
        lines.append(f"エラー: {summary['error']}")
    return "\n".join(lines) if lines else "（対象なし）"


def _kind_for_channel(channel: discord.abc.Messageable | None) -> str | None:
    if channel is None:
        return None
    channel_id = getattr(channel, "id", None)
    if isinstance(channel, discord.Thread):
        parent = channel.parent
        if parent is not None:
            channel_id = parent.id
    if channel_id is None:
        return None
    return cfg.FANPOINT_CHANNEL_KINDS.get(int(channel_id))


def _gacha_id_autocomplete(mod: object, current: str) -> list[app_commands.Choice[str]]:
    """ペット／作品の ID 候補。入力で ID・タイトルを絞り最大25件。"""
    q = (current or "").strip().lower()
    load_index = getattr(mod, "load_index")
    get_entry = getattr(mod, "get_entry")
    state_gacha = getattr(mod, "STATE_GACHA")
    state_waiting = getattr(mod, "STATE_WAITING")
    state_save = getattr(mod, "STATE_SAVE_UNTIL")
    data = load_index()
    entries = data.get("entries") or {}
    ordered: list[str] = []
    seen: set[str] = set()
    for key in ("gacha_order", "waiting_order"):
        for raw in data.get(key) or []:
            pid = str(raw)
            if pid in seen or pid not in entries:
                continue
            seen.add(pid)
            ordered.append(pid)
    for pid in entries:
        sp = str(pid)
        if sp in seen:
            continue
        seen.add(sp)
        ordered.append(sp)

    out: list[app_commands.Choice[str]] = []
    for pid in ordered:
        entry = get_entry(pid, data)
        if entry is None:
            continue
        label = entry.label()
        hay = f"{entry.id} {label} {entry.state}".lower()
        if q and q not in hay:
            continue
        if entry.state == state_waiting:
            mark = "待機 "
        elif entry.state == state_save:
            mark = "保存 "
        elif entry.state == state_gacha:
            mark = ""
        else:
            mark = f"{entry.state} "
        out.append(
            app_commands.Choice(
                name=f"{mark}{label} ({entry.id})"[:100],
                value=str(entry.id)[:100],
            )
        )
        if len(out) >= 25:
            break
    return out


async def _pet_id_autocomplete_fn(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    return _gacha_id_autocomplete(pets, current)


async def _art_id_autocomplete_fn(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    return _gacha_id_autocomplete(arts, current)


async def _shop_item_id_autocomplete_fn(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    q = (current or "").strip().lower()
    out: list[app_commands.Choice[str]] = []
    for item in shop_catalog.get_catalog().items():
        cid = str(item.get("id") or "").strip()
        if not cid:
            continue
        label = str(item.get("label") or cid)
        kind = str(item.get("kind") or "")
        hay = f"{cid} {label} {kind}".lower()
        if q and q not in hay:
            continue
        out.append(
            app_commands.Choice(
                name=f"{label} ({cid})"[:100],
                value=cid[:100],
            )
        )
        if len(out) >= 25:
            break
    return out


async def _question_id_autocomplete_fn(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    from fanpoint import questions as qmod

    q = (current or "").strip().lower()
    store = get_store()
    out: list[app_commands.Choice[str]] = []
    for row in qmod.list_questions(store, limit=100):
        qid = str(row.get("id") or "")
        if not qid:
            continue
        st = qmod.status_label(str(row.get("status") or ""))
        name = str(row.get("display_name") or "")
        hay = f"{qid} {st} {name} {row.get('status') or ''}".lower()
        if q and q not in hay:
            continue
        out.append(
            app_commands.Choice(
                name=f"{qid} [{st}] {name}"[:100],
                value=qid[:100],
            )
        )
        if len(out) >= 25:
            break
    return out


async def _art_submit_id_autocomplete_fn(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    q = (current or "").strip().lower()
    store = get_store()
    out: list[app_commands.Choice[str]] = []
    for row in art_submits.list_submissions(store, limit=100):
        sid = str(row.get("id") or "")
        if not sid:
            continue
        st = art_submits.status_label(str(row.get("status") or ""))
        title = str(row.get("title") or "").strip()
        anon = "匿名" if row.get("anonymous") else "記名"
        hay = f"{sid} {st} {title} {anon} {row.get('status') or ''}".lower()
        if q and q not in hay:
            continue
        label = title or ("zip" if row.get("from_zip") else sid)
        out.append(
            app_commands.Choice(
                name=f"{sid} [{st}/{anon}] {label}"[:100],
                value=sid[:100],
            )
        )
        if len(out) >= 25:
            break
    return out


class FanpointCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.store = get_store()
        polls.ensure_seed(self.store)
        self._rank_refresh_task: asyncio.Task | None = None
        self._last_ledger_prune_at: float | None = None

    async def cog_load(self) -> None:
        self.bot.add_view(ShopPanelView())
        self.bot.add_view(RankToggleView())
        self.bot.add_view(QuestionPanelView())
        self.bot.add_view(StaffQuestionView())
        self.bot.add_view(StaffArtSubmitView())
        self.bot.add_view(StaffZipReviewView())
        active = polls.get_active(self.store)
        if active and not active.get("closed"):
            self.bot.add_view(PollVoteView(active))
        ranking.set_change_hook(self.schedule_rank_refresh)
        if not self.poll_scheduler.is_running():
            self.poll_scheduler.start()
        if not self.rental_expire_loop.is_running():
            self.rental_expire_loop.start()
        if not self.pet_maintenance_loop.is_running():
            self.pet_maintenance_loop.start()
        try:
            shop_shoulders.discard_title_user_data(self.store)
        except Exception:
            logger.exception("旧称号データの破棄に失敗しました code=FP-TITLE-DISCARD-01")
        try:
            from fanpoint import card_demo_seed

            if cfg.FANPOINT_CARD_DEMO_SEED:
                card_demo_seed.seed_demo_seals_if_enabled()
            else:
                # 本番想定: フラグOFFなら残っている仮シールを掃除
                card_demo_seed.purge_demo_seals()
        except Exception:
            logger.exception("プロフィールカード仮シールの投入／掃除に失敗しました code=FP-CARD-DEMO-01")
        try:
            # 全件サムネ先行生成は起動時メモリを食うのでしない（表示時／新規取込時のみ）
            n = pets.scan_pet_dir()
            logger.info(
                "ペット起動スキャン: 新規 %s 件／ガチャ側 %s 件／待機 %s 件",
                n,
                len(pets.gacha_entries()),
                len(pets.waiting_entries()),
            )
        except Exception:
            logger.exception("ペット起動スキャンに失敗しました code=FP-PET-SCAN-01")
        try:
            orphans = arts.scan_art_dir()
            logger.info(
                "絵起動スキャン: 未取り込み %s 件／ガチャ側 %s 件／待機 %s 件",
                orphans,
                len(arts.gacha_entries()),
                len(arts.waiting_entries()),
            )
        except Exception:
            logger.exception("絵起動スキャンに失敗しました code=FP-ART-SCAN-01")
        asyncio.create_task(self._maybe_color_migrate())

    async def cog_unload(self) -> None:
        ranking.set_change_hook(None)
        if self.pet_maintenance_loop.is_running():
            self.pet_maintenance_loop.cancel()
        self.poll_scheduler.cancel()
        self.rental_expire_loop.cancel()
        if self._rank_refresh_task and not self._rank_refresh_task.done():
            self._rank_refresh_task.cancel()
        try:
            self.store.flush()
        except Exception:
            logger.exception("fanpoint 終了時の flush に失敗しました code=FP-STORE-02")

    async def _maybe_color_migrate(self) -> None:
        await self.bot.wait_until_ready()
        if not cfg.FANPOINT_ENABLED:
            return
        if self.store.data.get("color_migrated"):
            return
        if not shop_colors.color_items():
            return
        guild = self._guild()
        if guild is None:
            return
        try:
            if guild.member_count and len(guild.members) < (guild.member_count or 0):
                await guild.chunk()
        except Exception:
            logger.debug("メンバーチャンクをスキップしました")
        count = shop_colors.run_migration(self.store, guild)
        logger.info("色ロール初回マイグレーション: %s 人", count)

    def schedule_rank_refresh(self) -> None:
        if not cfg.FANPOINT_ENABLED:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        if self._rank_refresh_task and not self._rank_refresh_task.done():
            self._rank_refresh_task.cancel()
        self._rank_refresh_task = loop.create_task(self._debounced_rank_refresh())

    async def _debounced_rank_refresh(self) -> None:
        try:
            await asyncio.sleep(max(1, cfg.FANPOINT_RANK_DEBOUNCE_SECONDS))
            await self.refresh_rank_panels()
        except asyncio.CancelledError:
            return
        except Exception:
            logger.exception("ランキング自動更新に失敗しました code=FP-RANK-REFRESH-01")

    def _guild(self) -> discord.Guild | None:
        if GUILD_ID:
            return self.bot.get_guild(GUILD_ID)
        for g in self.bot.guilds:
            return g
        return None

    def _excluded_ids(self, guild: discord.Guild | None) -> set[int]:
        if guild is None:
            return set()
        return {m.id for m in guild.members if m.bot or _excluded(m)}

    def _live_rank_allowed_ids(self, guild: discord.Guild | None) -> set[int] | None:
        """ライブランキング掲載可（在籍・非Bot・非除外）。guild 不明時はフィルタなし。"""
        if guild is None:
            return None
        return {m.id for m in guild.members if not m.bot and not _excluded(m)}

    async def refresh_rank_panels(self) -> None:
        if not cfg.FANPOINT_ENABLED or not cfg.FANPOINT_RANK_CHANNEL_ID:
            return
        guild = self._guild()
        channel = self.bot.get_channel(cfg.FANPOINT_RANK_CHANNEL_ID)
        if not isinstance(channel, discord.TextChannel):
            return
        from fanpoint import admin_seed

        allowed = admin_seed.expand_allowed_ids(
            self.store, self._live_rank_allowed_ids(guild)
        )
        panels = self.store.data.setdefault("panels", {})
        mode = panels.get("rank_toggle_mode") or "monthly"
        if mode not in {"monthly", "total"}:
            mode = "monthly"
            panels["rank_toggle_mode"] = mode
        rows = ranking.leaderboard(self.store, mode=mode, allowed_user_ids=allowed)
        embed = ranking.build_toggle_embed(guild, mode, rows, store=self.store)
        view = RankToggleView(mode)
        toggle_id = panels.get("rank_toggle_message_id")
        if toggle_id:
            try:
                message = await channel.fetch_message(int(toggle_id))
                await message.edit(embed=embed, view=view)
                self.bot.add_view(view)
                return
            except discord.NotFound:
                logger.info("ランキングパネル消失のため再投稿する code=FP-RANK-REPOST-01 id=%s", toggle_id)
                panels.pop("rank_toggle_message_id", None)
            except discord.HTTPException:
                logger.warning("ランキングの編集に失敗しました code=FP-RANK-EDIT-01 id=%s", toggle_id)
                return
        try:
            sent = await channel.send(embed=embed, view=view)
            panels["rank_toggle_message_id"] = sent.id
            self.store.save()
            self.bot.add_view(view)
        except discord.HTTPException:
            logger.exception("ランキングの再投稿に失敗しました code=FP-RANK-REPOST-02")

    async def _post_history(self, month: str, *, force: bool = False) -> str:
        """成功時は空文字、失敗時は管理者向けメッセージ。"""
        if not force and ranking.history_was_posted(self.store, month):
            return msg.ADM_OK.format(detail=f"{month} はもう投稿済み")
        channel_id = cfg.FANPOINT_HISTORY_CHANNEL_ID
        channel = self.bot.get_channel(channel_id or 0)
        if not isinstance(channel, discord.TextChannel):
            return msg.ADM_HISTORY_NO_CH
        # まだ当月扱いで残っている点をアーカイブへ寄せる
        ranking.roll_all_months(self.store)
        rows = ranking.archive_rows(self.store, month)
        if not rows and month == previous_month_key():
            # 直前まで当月だったデータを拾う（ロール後はアーカイブに入っている想定）
            rows = ranking.archive_rows(self.store, month)
        if not rows:
            return msg.ADM_HISTORY_EMPTY.format(month=month)
        guild = self._guild()
        exclude = self._excluded_ids(guild)
        # 履歴は退室者も掲載可（除外ロール・Botのみ落とす）
        filtered = [(uid, pts) for uid, pts in rows if uid not in exclude]
        embed = ranking.build_history_embed(month, filtered, guild)
        try:
            await channel.send(embed=embed)
        except discord.HTTPException:
            logger.exception("履歴投稿に失敗しました code=FP-HIST-POST-01")
            return msg.ADM_FAIL.format(detail="履歴を投稿できなかった", code="FP-HIST-POST-01")

        ranking.mark_history_posted(self.store, month)
        return ""

    async def _month_rollover_if_needed(self) -> None:
        n = now()
        if n.day != 1:
            # 遅延起動向け: 未投稿の前月があれば日を問わず一度だけ寄せる
            prev = previous_month_key()
            if ranking.history_was_posted(self.store, prev):
                return
            # アーカイブが空ならまだロール不要
            if not ranking.archive_rows(self.store, prev):
                # ユーザーに前月データが残っていればロール
                has_prev = False
                for user in (self.store.data.get("users") or {}).values():
                    if isinstance(user, dict) and (user.get("monthly_month") or "") == prev:
                        has_prev = True
                        break
                if not has_prev:
                    return
        prev = previous_month_key()
        if ranking.history_was_posted(self.store, prev):
            ranking.roll_all_months(self.store)
            return
        ranking.roll_all_months(self.store)
        err = await self._post_history(prev)
        if err and "アーカイブがない" in err:
            # 点ゼロ月は空でも「投稿済み」扱いにして繰り返しを防ぐ
            ranking.mark_history_posted(self.store, prev)
            logger.info("前月アーカイブ空のため履歴投稿をスキップしました（%s）", prev)
        elif err:
            logger.warning("月初履歴投稿: %s", err)
        await self.refresh_rank_panels()

    async def _ops_stock_check_safe(self) -> None:
        try:
            from fanpoint.stock_alerts import check_and_notify_stock

            await check_and_notify_stock(self.bot)
        except Exception:
            logger.debug("在庫アラート処理をスキップ", exc_info=True)

    async def _refresh_shop_panel_safe(self) -> None:
        try:
            from fanpoint.shop_panel_refresh import refresh_shop_panel

            await refresh_shop_panel(self.bot)
        except Exception:
            logger.debug("ショップパネル自動更新をスキップしました", exc_info=True)

    async def _run_pet_monthly_promote(self) -> pets.PromoteResult:
        result = pets.run_monthly_promote(self.store)
        if result.promoted_ids or result.retired_ids:
            logger.info(
                "ペット月次投入: +%s／排出停止 %s／残枠 %s",
                len(result.promoted_ids),
                len(result.retired_ids),
                result.remaining_quota,
            )
            await self._refresh_shop_panel_safe()
        if result.promoted_ids:
            from fanpoint.gacha_announce import announce_pool_update

            await announce_pool_update(
                self.bot,
                pool="pet",
                source="monthly",
                promoted_count=len(result.promoted_ids),
            )
        if result.retired_ids:
            fails = await self._notify_pet_save_until(result.retired_ids, result.save_until_iso)
            if fails:
                logger.warning("ペット保存期限DMに失敗しました count=%s", fails)
        return result

    async def _run_art_monthly_promote(self) -> arts.PromoteResult:
        result = arts.run_monthly_promote(self.store)
        if result.promoted_ids or result.retired_ids:
            logger.info(
                "絵月次投入: +%s／排出停止 %s／残枠 %s",
                len(result.promoted_ids),
                len(result.retired_ids),
                result.remaining_quota,
            )
            await self._refresh_shop_panel_safe()
        if result.promoted_ids:
            from fanpoint.gacha_announce import announce_pool_update

            await announce_pool_update(
                self.bot,
                pool="art",
                source="monthly",
                promoted_count=len(result.promoted_ids),
            )
        if result.retired_ids:
            fails = await self._notify_art_save_until(result.retired_ids, result.save_until_iso)
            if fails:
                logger.warning("絵保存期限DMに失敗しました count=%s", fails)
        return result

    async def _notify_pet_save_until(
        self,
        pet_ids: list[str],
        save_until_iso: str | None,
    ) -> int:
        """所持者へ保存促しDM。失敗件数を返す。"""
        fails = 0
        until_ja = pets.format_save_until_ja(save_until_iso) if save_until_iso else "-"
        for pid in pet_ids:
            entry = pets.get_entry(pid)
            if entry is None:
                continue
            owners = pets.owners_of(self.store, pid)
            for uid in owners:
                try:
                    user = self.bot.get_user(uid) or await self.bot.fetch_user(uid)
                    content = msg.MSG_PET_DM_SAVE.format(label=entry.label(), until=until_ja)
                    kwargs: dict = {"content": content}
                    if entry.path.is_file():
                        kwargs["file"] = discord.File(entry.path, filename=entry.path.name)
                    sent = await user.send(**kwargs)
                    pets.record_dm(
                        user_id=uid,
                        pet_id=pid,
                        channel_id=sent.channel.id,
                        message_id=sent.id,
                    )
                except Exception as exc:
                    fails += 1
                    pets.record_dm_failure(user_id=uid, pet_id=pid, reason=str(exc))
                    logger.info("ペット保存DM失敗 user=%s pet=%s", uid, pid, exc_info=True)
        return fails

    async def _author_display_name(self, author_id: int) -> str:
        guild = self._guild()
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

    async def _notify_art_save_until(
        self,
        art_ids: list[str],
        save_until_iso: str | None,
    ) -> int:
        """所持者へ絵の保存促しDM。失敗件数を返す。"""
        fails = 0
        until_ja = arts.format_save_until_ja(save_until_iso) if save_until_iso else "-"
        for aid in art_ids:
            entry = arts.get_entry(aid)
            if entry is None:
                continue
            owners = arts.owners_of(self.store, aid)
            author = (
                msg.MSG_ART_AUTHOR_ANON
                if arts.is_anonymous(entry)
                else await self._author_display_name(entry.author_id)
            )
            for uid in owners:
                try:
                    user = self.bot.get_user(uid) or await self.bot.fetch_user(uid)
                    content = msg.MSG_ART_DM_SAVE.format(
                        label=entry.label(),
                        author=author,
                        until=until_ja,
                    )
                    kwargs: dict = {"content": content}
                    if entry.path.is_file():
                        kwargs["file"] = discord.File(entry.path, filename=entry.path.name)
                    sent = await user.send(**kwargs)
                    arts.record_dm(
                        user_id=uid,
                        art_id=aid,
                        channel_id=sent.channel.id,
                        message_id=sent.id,
                    )
                except Exception as exc:
                    fails += 1
                    arts.record_dm_failure(user_id=uid, art_id=aid, reason=str(exc))
                    logger.info("絵保存DM失敗 user=%s art=%s", uid, aid, exc_info=True)
        return fails

    async def _delete_pet_dms(self, records: list[dict]) -> None:
        for row in records:
            try:
                ch_id = int(row.get("channel_id"))
                msg_id = int(row.get("message_id"))
            except (TypeError, ValueError):
                continue
            try:
                channel = self.bot.get_channel(ch_id) or await self.bot.fetch_channel(ch_id)
                if channel is None:
                    continue
                m = await channel.fetch_message(msg_id)
                await m.delete()
            except Exception:
                logger.debug("ペット案内DM削除をスキップしました ch=%s msg=%s", ch_id, msg_id, exc_info=True)

    async def _delete_art_dms(self, records: list[dict]) -> None:
        for row in records:
            try:
                ch_id = int(row.get("channel_id"))
                msg_id = int(row.get("message_id"))
            except (TypeError, ValueError):
                continue
            try:
                channel = self.bot.get_channel(ch_id) or await self.bot.fetch_channel(ch_id)
                if channel is None:
                    continue
                m = await channel.fetch_message(msg_id)
                await m.delete()
            except Exception:
                logger.debug("絵案内DM削除をスキップしました ch=%s msg=%s", ch_id, msg_id, exc_info=True)

    # --- スケジューラ ---

    @tasks.loop(minutes=1)
    async def poll_scheduler(self) -> None:
        if not cfg.FANPOINT_ENABLED:
            return
        n = now()
        await self._launch_cutover_if_due()
        # 月初ロール／履歴／ペット待機→ガチャ
        if n.hour == 0 and n.minute == 0:
            await self._month_rollover_if_needed()
            if n.day == 1:
                await self._run_pet_monthly_promote()
                await self._run_art_monthly_promote()
        elif n.day == 1 and n.hour == 0 and n.minute <= 5:
            await self._month_rollover_if_needed()
            await self._run_pet_monthly_promote()
            await self._run_art_monthly_promote()

        if not cfg.FANPOINT_POLL_CHANNEL_ID:
            return
        # 締め
        active = polls.get_active(self.store)
        if active and not active.get("closed"):
            if n.hour > cfg.FANPOINT_POLL_CLOSE_HOUR or (
                n.hour == cfg.FANPOINT_POLL_CLOSE_HOUR and n.minute >= cfg.FANPOINT_POLL_CLOSE_MINUTE
            ):
                await self._close_active_poll()
        # 投稿（0:00台の指定分）
        if n.hour == cfg.FANPOINT_POLL_HOUR and n.minute == cfg.FANPOINT_POLL_MINUTE:
            day = n.strftime("%Y-%m-%d")
            active = polls.get_active(self.store)
            if active and active.get("day") == day and not active.get("closed"):
                return
            if active and active.get("day") == day and active.get("posted"):
                return
            await self._post_daily_poll()

    @poll_scheduler.before_loop
    async def before_poll_scheduler(self) -> None:
        await self.bot.wait_until_ready()
        if cfg.FANPOINT_ENABLED:
            await self._launch_cutover_if_due()
            await self._month_rollover_if_needed()
            await self._poll_catchup()

    async def _refresh_panels_after_cutover(self) -> None:
        """切替後: ランキング／ショップ／おしーそへ送るパネルを更新。"""
        await self.refresh_rank_panels()
        try:
            from fanpoint.shop_panel_refresh import refresh_shop_panel

            await refresh_shop_panel(self.bot)
        except Exception:
            logger.debug("切替後ショップ refresh をスキップ", exc_info=True)
        guild = self._guild()
        if guild is not None:
            try:
                result = await self._install_question_panel(guild)
                if not result.ok:
                    logger.warning(
                        "切替後の質問箱パネル更新失敗 detail=%s",
                        result.detail,
                    )
            except Exception:
                logger.exception("切替後の質問箱パネル更新に失敗")
        await self._ops_stock_check_safe()

    async def _launch_cutover_if_due(self) -> None:
        """FANPOINT_LAUNCH_AT 到達後・未実行なら一回限りの本番切替。"""
        from fanpoint import launch_cutover

        if not launch_cutover.is_launch_due(self.store):
            return

        async def _post_history() -> None:
            mk = ranking.snapshot_current_month(self.store)
            err = await self._post_history(mk)
            if err:
                logger.warning("切替時の月次履歴: %s", err)

        await launch_cutover.run_launch_cutover(
            self.store,
            guild=self._guild(),
            post_history=_post_history,
            refresh_panels=self._refresh_panels_after_cutover,
        )

    @tasks.loop(seconds=cfg.FANPOINT_RENTAL_EXPIRE_INTERVAL_SECONDS)
    async def rental_expire_loop(self) -> None:
        if not cfg.FANPOINT_ENABLED:
            return
        try:
            color_ids = shop_colors.purge_all_expired(self.store)
            shoulder_ids = shop_shoulders.purge_all_expired(self.store)
            changed = sorted(set(color_ids) | set(shoulder_ids))
            if changed:
                logger.info("期間特典の満了処理: %s 人", len(changed))
                ranking.notify_change()
                await self._sync_roles_after_rental_expire(changed)
        except Exception:
            logger.exception("期間特典の満了スキャンに失敗しました code=FP-RENTAL-EXPIRE-01")

    @rental_expire_loop.before_loop
    async def before_rental_expire_loop(self) -> None:
        await self.bot.wait_until_ready()

    @tasks.loop(minutes=1)
    async def pet_maintenance_loop(self) -> None:
        if not cfg.FANPOINT_ENABLED:
            return
        try:
            purged = pets.purge_expired(self.store)
            if purged.removed_pet_ids:
                await self._delete_pet_dms(purged.dm_targets)
                logger.info("ペット期限切れ削除: %s 件", len(purged.removed_pet_ids))
        except Exception:
            logger.exception("ペット期限切れ処理に失敗しました code=FP-PET-PURGE-01")
        try:
            purged_art = arts.purge_expired(self.store)
            if purged_art.removed_art_ids:
                await self._delete_art_dms(purged_art.dm_targets)
                logger.info("絵期限切れ削除: %s 件", len(purged_art.removed_art_ids))
        except Exception:
            logger.exception("絵期限切れ処理に失敗しました code=FP-ART-PURGE-01")
        try:
            cleared = await self._clear_old_art_submit_previews()
            if cleared:
                logger.info("作品募集審査CHプレビュー掃除: %s 件", cleared)
        except Exception:
            logger.exception(
                "作品募集審査CHプレビュー掃除に失敗しました code=FP-ART-SUBMIT-PREVIEW-01"
            )
        try:
            self._maybe_prune_point_ledgers()
        except Exception:
            logger.exception("加点帳簿の掃除に失敗しました code=FP-LEDGER-PRUNE-01")

    def _maybe_prune_point_ledgers(self) -> None:
        import time

        from fanpoint.points import prune_point_ledgers

        interval_h = max(1, int(cfg.FANPOINT_LEDGER_PRUNE_INTERVAL_HOURS))
        now_m = time.monotonic()
        if self._last_ledger_prune_at is not None:
            if now_m - self._last_ledger_prune_at < interval_h * 3600:
                return
        stats = prune_point_ledgers(self.store)
        self._last_ledger_prune_at = now_m
        removed = int(stats.get("ledger") or 0) + int(stats.get("credits") or 0) + int(
            stats.get("flex") or 0
        )
        if removed:
            logger.info(
                "加点帳簿を掃除した ledger=%s credits=%s flex=%s keep_days=%s",
                stats.get("ledger"),
                stats.get("credits"),
                stats.get("flex"),
                cfg.FANPOINT_LEDGER_KEEP_DAYS,
            )

    @pet_maintenance_loop.before_loop
    async def before_pet_maintenance_loop(self) -> None:
        await self.bot.wait_until_ready()

    async def _clear_old_art_submit_previews(self) -> int:
        """採用／却下から N 日経過した審査投稿の添付だけ外す。"""
        ch_id = int(cfg.FANPOINT_ART_SUBMIT_STAFF_CHANNEL_ID or 0)
        if not ch_id:
            return 0
        candidates = art_submits.list_preview_clear_candidates(self.store, limit=5)
        if not candidates:
            return 0
        channel = self.bot.get_channel(ch_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(ch_id)
            except Exception:
                logger.warning(
                    "作品募集プレビュー掃除: 審査CH取得失敗 id=%s", ch_id, exc_info=True
                )
                return 0
        cleared = 0
        for row in candidates:
            sid = str(row.get("id") or "")
            mid = int(row.get("staff_message_id") or 0)
            if not sid or not mid:
                continue
            try:
                message = await channel.fetch_message(mid)
                if message.attachments:
                    await message.edit(attachments=[])
            except discord.NotFound:
                pass
            except discord.HTTPException:
                logger.info(
                    "作品募集プレビュー掃除スキップ id=%s msg=%s", sid, mid, exc_info=True
                )
                continue
            except Exception:
                logger.exception("作品募集プレビュー掃除失敗 id=%s msg=%s", sid, mid)
                continue
            art_submits.mark_staff_preview_cleared(self.store, sid)
            cleared += 1
        return cleared

    async def _sync_roles_after_rental_expire(self, user_ids: list[int]) -> None:
        guild = self._guild()
        if guild is None:
            return
        color_ids = shop_colors.shop_role_ids()
        shoulder_ids = shop_shoulders.shop_role_ids()
        for uid in user_ids:
            member = guild.get_member(uid)
            if member is None:
                continue
            user = self.store.user(uid)
            try:
                await shop_colors.sync_member_roles(
                    member,
                    equip_role_id=shop_colors.equipped_id(user),
                    shop_ids=color_ids,
                )
                await shop_shoulders.sync_member_roles(
                    member,
                    equip_role_id=shop_shoulders.equipped_id(user),
                    shop_ids=shoulder_ids,
                )
            except Exception:
                logger.exception("満了後のロール同期に失敗しました user=%s", uid)

    async def _close_active_poll(self) -> None:
        active = polls.get_active(self.store)
        if not active or active.get("closed"):
            return
        active["closed"] = True
        polls.set_active(self.store, active)
        channel = self.bot.get_channel(cfg.FANPOINT_POLL_CHANNEL_ID or 0)
        mid = active.get("message_id")
        if isinstance(channel, discord.TextChannel) and mid:
            try:
                m = await channel.fetch_message(int(mid))
                # 締め後はボタンなし（固定 custom_id の誤クリックで別日を書き換えない）
                await m.edit(content=None, view=PollVoteView(active, closed=True))
            except Exception as exc:
                from fanpoint.discord_safe import log_message_gone_or_http

                log_message_gone_or_http(
                    logger,
                    exc,
                    gone=(
                        f"アンケート締め: 投稿なしのため編集をスキップしました "
                        f"code=FP-POLL-CLOSE-01 id={mid}"
                    ),
                    other=(
                        f"アンケート締めの編集に失敗しました "
                        f"code=FP-POLL-CLOSE-01 id={mid}"
                    ),
                )

    async def _post_daily_poll(
        self,
        *,
        interaction: discord.Interaction | None = None,
    ) -> bool:
        """日次アンケートを1問投稿。成功なら True。

        interaction あり: 権限不足は実行前に ephemeral。
        なし（自動）: 権限不足は warning ログのみ。
        CH／権限の確認は、進行中締め・プール取出より先に行う。
        """
        channel = self.bot.get_channel(cfg.FANPOINT_POLL_CHANNEL_ID or 0)
        if not isinstance(channel, discord.TextChannel):
            logger.warning("アンケートCHを取得できません code=FP-POLL-ENV-01")
            if interaction is not None:
                await send_ephemeral(
                    interaction,
                    msg.ADM_FAIL.format(
                        detail="アンケートCHが未設定か取得できなかった",
                        code="FP-POLL-ENV-01",
                    ),
                    persist=True,
                )
            return False
        need = (
            SEND_POLL_EVERYONE
            if cfg.FANPOINT_POLL_MENTION_EVERYONE
            else SEND_POLL
        )
        if interaction is not None:
            if not await ensure_channel_perms(
                interaction, channel, *need, code="FP-POLL-PERM-01"
            ):
                return False
        elif not log_missing_channel_perms(
            logger,
            channel,
            *need,
            code="FP-POLL-PERM-01",
            context="アンケート投稿",
        ):
            return False

        await self._close_active_poll()
        from_forced = polls.get_forced_next(self.store) is not None
        item = polls.pop_for_post(self.store)
        if item is None:
            logger.warning(msg.ADM_POLL_EMPTY)
            return False
        active = {
            "day": now().strftime("%Y-%m-%d"),
            "question": item["question"],
            "option_a": item["option_a"],
            "option_b": item["option_b"],
            "points": cfg.FANPOINT_POLL_POINTS,
            "votes": {},
            "awarded": {},
            "closed": False,
            "posted": True,
        }
        view = PollVoteView(active)
        try:
            # Components V2: content は使わず LayoutView のみ（@everyone は TextDisplay 内）
            am = (
                discord.AllowedMentions(everyone=True)
                if cfg.FANPOINT_POLL_MENTION_EVERYONE
                else discord.AllowedMentions.none()
            )
            sent = await channel.send(view=view, allowed_mentions=am)
            active["message_id"] = sent.id
            polls.set_active(self.store, active)
            self.bot.add_view(view)
            await self._ops_stock_check_safe()
            return True
        except discord.HTTPException:
            logger.exception("アンケート投稿に失敗しました code=FP-POLL-POST-01")
            # 予約経由なら予約へ戻す（ランダム取出分はプール末尾）
            if from_forced:
                self.store.data["poll_next"] = {
                    "question": item["question"],
                    "option_a": item["option_a"],
                    "option_b": item["option_b"],
                }
                self.store.save()
            else:
                polls.add_poll(
                    self.store, item["question"], item["option_a"], item["option_b"]
                )
            if interaction is not None:
                await send_ephemeral(
                    interaction,
                    msg.ADM_FAIL.format(
                        detail="アンケートを投稿できなかった",
                        code="FP-POLL-POST-01",
                    ),
                    persist=True,
                )
            return False

    async def _poll_catchup(self) -> None:
        """起動時など、日付をまたいだ未締め・未投稿を取り戻す。"""
        if not cfg.FANPOINT_POLL_CHANNEL_ID:
            return
        today = now().strftime("%Y-%m-%d")
        n = now()
        past_post = (n.hour, n.minute) >= (cfg.FANPOINT_POLL_HOUR, cfg.FANPOINT_POLL_MINUTE)
        active = polls.get_active(self.store)
        day = str((active or {}).get("day") or "")

        if active and day and day < today:
            if not active.get("closed"):
                logger.info("アンケート catch-up: 前日分を締め day=%s", day)
                await self._close_active_poll()
            if past_post:
                logger.info("アンケート catch-up: 本日分を投稿")
                await self._post_daily_poll()
            return

        if active and day == today and not active.get("closed"):
            return
        if active and day == today and active.get("closed"):
            return
        if past_post and (active is None or active.get("closed")):
            logger.info("アンケート catch-up: 未投稿のため本日分を投稿")
            await self._post_daily_poll()

    # --- メッセージ／リアクション ---

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if not cfg.FANPOINT_ENABLED:
            return
        if message.guild is None:
            return

        kind = _kind_for_channel(message.channel)
        if kind is None or kind in {"buildcard"}:
            return

        # notify は別Bot投稿でも先付けする。それ以外は人の投稿のみ
        if kind == "notify":
            await self._pre_react(message)
            return
        if message.author.bot:
            return

        content = (message.content or "").strip()
        has_attach = bool(message.attachments)
        has_sticker_only = bool(message.stickers) and not content and not has_attach
        if has_sticker_only or (not content and not has_attach):
            return

        excluded = _excluded(
            message.author if isinstance(message.author, discord.Member) else None
        )
        store = self.store
        uid = message.author.id
        mid = message.id

        if kind == "chat":
            if not excluded:
                points.try_chat_post(store, uid, mid)
        elif kind == "info":
            # 先付けは運営・除外でも付ける。加点だけスキップ
            if not excluded:
                points.try_info_post(store, uid, mid)
            await self._pre_react(message)
        elif kind == "flex":
            if not excluded:
                points.try_flex_post(store, uid, mid)
            await self._pre_react(message)
        elif kind == "gquestion":
            if excluded:
                return
            if not isinstance(message.channel, discord.Thread):
                return
            is_starter = False
            try:
                history = [m async for m in message.channel.history(limit=2, oldest_first=True)]
                is_starter = len(history) == 1 or (history and history[0].id == message.id)
            except discord.HTTPException:
                is_starter = False
            if is_starter:
                points.try_gquestion_thread(store, uid, mid)
            elif message.channel.owner_id == uid:
                return
            else:
                points.try_gquestion_reply(store, uid, mid, message.channel.id)

    async def _pre_react(self, message: discord.Message) -> None:
        channel = message.channel
        if isinstance(channel, discord.abc.GuildChannel):
            if not log_missing_channel_perms(
                logger,
                channel,
                "add_reactions",
                code="FP-REACT-PERM-01",
                context="先付けリアクション",
            ):
                return
        for emoji in cfg.FANPOINT_EMOJI:
            try:
                await message.add_reaction(emoji)
            except discord.HTTPException:
                logger.debug("先付けリアクション失敗 message=%s emoji=%s", message.id, emoji)
                break

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        await self._on_reaction(payload, added=True)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent) -> None:
        await self._on_reaction(payload, added=False)

    async def _on_reaction(self, payload: discord.RawReactionActionEvent, *, added: bool) -> None:
        if not cfg.FANPOINT_ENABLED:
            return
        if payload.guild_id is None or payload.user_id == (self.bot.user.id if self.bot.user else 0):
            return
        kind = cfg.FANPOINT_CHANNEL_KINDS.get(payload.channel_id)
        if kind is None:
            channel = self.bot.get_channel(payload.channel_id)
            if isinstance(channel, discord.Thread) and channel.parent_id:
                kind = cfg.FANPOINT_CHANNEL_KINDS.get(channel.parent_id)
        if kind not in {"info", "flex", "notify"}:
            return

        emoji = str(payload.emoji)
        if emoji not in cfg.FANPOINT_EMOJI and getattr(payload.emoji, "name", None) not in cfg.FANPOINT_EMOJI:
            names = {e for e in cfg.FANPOINT_EMOJI}
            if emoji not in names and str(payload.emoji.name or "") not in names:
                return

        guild = self.bot.get_guild(payload.guild_id)
        member = guild.get_member(payload.user_id) if guild else None
        if _excluded(member):
            return

        if not added:
            points.undo_reaction(self.store, payload.message_id, payload.user_id)
            return

        owner_id = None
        within = True
        channel = self.bot.get_channel(payload.channel_id)
        message = None
        if isinstance(channel, (discord.TextChannel, discord.Thread)):
            try:
                message = await channel.fetch_message(payload.message_id)
            except discord.HTTPException:
                message = None
        if message is not None:
            if message.author.bot:
                owner_id = points.flex_owner(self.store, message.id, None)
            else:
                owner_id = message.author.id
            if kind == "notify":
                age = (discord.utils.utcnow() - message.created_at).total_seconds()
                within = age <= cfg.FANPOINT_NOTIFY_REACTION_SECONDS

        # 運営・除外の投稿でも反応者の送信点は付ける。受信点だけ除外者へは付けない
        if owner_id is not None and guild is not None:
            owner_member = guild.get_member(owner_id)
            if _excluded(owner_member):
                owner_id = None

        points.try_reaction(
            self.store,
            message_id=payload.message_id,
            reactor_id=payload.user_id,
            owner_id=owner_id,
            kind=kind,
            within_notify_window=within,
        )

    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload: discord.RawMessageDeleteEvent) -> None:
        if not cfg.FANPOINT_ENABLED:
            return
        points.undo_message(self.store, payload.message_id)

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        """表示名変更・除外ロール変化でランキングをデバウンス更新する。"""
        if not cfg.FANPOINT_ENABLED:
            return
        name_changed = before.display_name != after.display_name or before.nick != after.nick
        exclude_changed = _excluded(before) != _excluded(after)
        if not name_changed and not exclude_changed:
            return
        if exclude_changed or ranking.user_has_points(self.store, after.id):
            self.schedule_rank_refresh()

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        if not cfg.FANPOINT_ENABLED:
            return
        if ranking.user_has_points(self.store, member.id):
            self.schedule_rank_refresh()

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if not cfg.FANPOINT_ENABLED:
            return
        if ranking.user_has_points(self.store, member.id):
            self.schedule_rank_refresh()

    # --- 管理コマンド ---

    fanpoint = app_commands.Group(name="fanpoint", description="囲い隊ポイント（管理）")
    rank = app_commands.Group(name="rank", description="ランキングパネル・履歴", parent=fanpoint)
    shop = app_commands.Group(name="shop", description="ショップパネル・商品カタログ", parent=fanpoint)
    question = app_commands.Group(name="question", description="質問箱", parent=fanpoint)

    async def install_hub_panels(self, guild: discord.Guild) -> list:
        """`/hub setup` 用。ランキング／交換所／質問箱。"""
        return [
            await self._install_rank_panel(guild),
            await self._install_shop_panel(guild),
            await self._install_question_panel(guild),
        ]

    async def _resolve_setup_text_channel(
        self, guild: discord.Guild, channel_id: int | None
    ) -> discord.TextChannel | None:
        if not channel_id:
            return None
        channel = guild.get_channel(channel_id)
        if channel is None:
            try:
                fetched = await guild.fetch_channel(channel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                return None
            channel = fetched
        return channel if isinstance(channel, discord.TextChannel) else None

    async def _install_rank_panel(self, guild: discord.Guild):
        from bot_perms import format_perm_labels, missing_channel_perm_labels
        from hub.panel_setup import SetupResult

        channel = await self._resolve_setup_text_channel(guild, cfg.FANPOINT_RANK_CHANNEL_ID)
        if channel is None:
            return SetupResult("rank", False, "CH未設定／取得失敗（`FP-RANK-ENV-01`）")
        missing = missing_channel_perm_labels(channel, *SEND_EMBED_PANEL)
        if missing:
            return SetupResult(
                "rank",
                False,
                f"権限不足 {format_perm_labels(missing)}（`FP-RANK-PERM-01`）",
            )
        from fanpoint import admin_seed

        allowed = admin_seed.expand_allowed_ids(
            self.store, self._live_rank_allowed_ids(guild)
        )
        panels = self.store.data.setdefault("panels", {})

        async def _delete_old(key: str) -> None:
            old_id = panels.get(key)
            if not old_id:
                return
            try:
                old = await channel.fetch_message(int(old_id))
                await old.delete()
            except discord.HTTPException:
                pass

        try:
            await _delete_old("rank_combined_message_id")
            await _delete_old("rank_toggle_message_id")
            rows = ranking.leaderboard(self.store, mode="monthly", allowed_user_ids=allowed)
            view = RankToggleView("monthly")
            sent = await channel.send(
                embed=ranking.build_toggle_embed(guild, "monthly", rows, store=self.store),
                view=view,
            )
            panels.pop("rank_combined_message_id", None)
            panels["rank_toggle_mode"] = "monthly"
            panels["rank_toggle_message_id"] = sent.id
            self.store.save()
            self.bot.add_view(view)
            return SetupResult("rank", True, f"#{channel.name}")
        except discord.HTTPException:
            logger.exception("ランキング設置に失敗しました code=FP-RANK-SETUP-01")
            return SetupResult("rank", False, "投稿失敗（`FP-RANK-SETUP-01`）")

    @rank.command(name="setup", description="ランキングパネルを設置／更新する（月間／累計切替）")
    async def setup_rank(self, interaction: discord.Interaction) -> None:
        if not await self._admin_gate(interaction):
            return
        if interaction.guild is None:
            return
        if not await defer_ephemeral(interaction):
            return
        result = await self._install_rank_panel(interaction.guild)
        if result.ok:
            await send_ephemeral(interaction, msg.ADM_RANK_SETUP)
        else:
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(detail=result.detail, code="FP-RANK-SETUP-01"),
                persist=True,
            )

    @rank.command(name="refresh", description="ランキングを強制更新する")
    async def refresh_cmd(self, interaction: discord.Interaction) -> None:
        if not await self._admin_gate(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        await self.refresh_rank_panels()
        await send_ephemeral(interaction, msg.ADM_RANK_REFRESH)

    @rank.command(name="history-post", description="指定月の履歴を履歴CHへ投稿する")
    @app_commands.describe(month="対象月 YYYY-MM（空なら前月）")
    async def history_post_cmd(self, interaction: discord.Interaction, month: str | None = None) -> None:
        if not await self._admin_gate(interaction):
            return
        target = (month or "").strip() or previous_month_key()
        if len(target) != 7 or target[4] != "-":
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(detail="月は YYYY-MM で入れてね", code="FP-HIST-FMT-01"),

                persist=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        # 手動再送は force
        if ranking.history_was_posted(self.store, target):
            posted = self.store.data.setdefault("history_posted", [])
            if target in posted:
                posted.remove(target)
                self.store.save()
        # 当月指定なら現状の月間を一時アーカイブして投稿
        if target == month_key():
            for uid_s, user in list((self.store.data.get("users") or {}).items()):
                if not isinstance(user, dict):
                    continue
                try:
                    uid = int(uid_s)
                except ValueError:
                    continue
                if (user.get("monthly_month") or "") == target:
                    ranking.merge_archive(self.store, target, uid, int(user.get("monthly") or 0))
            self.store.save()
        err = await self._post_history(target, force=True)
        if err:
            # 失敗系だけ残す（投稿済みなどの短い成功は消してよい）

            await send_ephemeral(interaction, err, persist=err.startswith("失敗"))

            return
        await send_ephemeral(interaction, msg.ADM_HISTORY_POSTED.format(month=target))

    async def _install_shop_panel(self, guild: discord.Guild):
        from bot_perms import (
            format_perm_labels,
            missing_channel_perm_labels,
            missing_guild_perm_labels,
        )
        from hub.panel_setup import SetupResult

        channel = await self._resolve_setup_text_channel(guild, cfg.FANPOINT_SHOP_CHANNEL_ID)
        if channel is None:
            return SetupResult("shop", False, "CH未設定／取得失敗（`FP-SHOP-ENV-01`）")
        missing = missing_channel_perm_labels(channel, *SEND_PANEL)
        if missing:
            return SetupResult(
                "shop",
                False,
                f"権限不足 {format_perm_labels(missing)}（`FP-SHOP-PERM-01`）",
            )
        g_miss = missing_guild_perm_labels(guild, "manage_roles")
        if g_miss:
            return SetupResult(
                "shop",
                False,
                f"権限不足 {format_perm_labels(g_miss)}（`FP-SHOP-PERM-02`）",
            )
        view = ShopPanelView()
        panels = self.store.data.setdefault("panels", {})
        old_id = panels.get("shop_message_id")
        try:
            from fanpoint.panel_message import edit_or_repost_layout
            from fanpoint.shop_panel_refresh import expected_shop_disabled

            sent = await edit_or_repost_layout(
                channel,
                old_message_id=int(old_id) if old_id else None,
                view=view,
                expect_disabled=expected_shop_disabled(),
            )
            panels["shop_message_id"] = sent.id
            self.store.save()
            self.bot.add_view(view)
        except Exception:
            logger.exception("ショップパネル設置に失敗しました code=FP-SHOP-SETUP-01")
            return SetupResult("shop", False, "投稿失敗（`FP-SHOP-SETUP-01`）")
        try:
            role_warns = await shop_colors.repair_colors_above_shoulders(guild)
        except Exception:
            logger.exception("ショップ設置後の色ロール位置修復に失敗")
            role_warns = ["ロール位置の自動修復に失敗した"]
        if role_warns:
            return SetupResult(
                "shop",
                True,
                f"#{channel.name}（ロール位置警告 {len(role_warns)} 件）",
            )
        return SetupResult("shop", True, f"#{channel.name}")

    @shop.command(name="setup", description="ショップパネルを設置／更新する")
    async def shop_setup(self, interaction: discord.Interaction) -> None:
        if not await self._admin_gate(interaction):
            return
        if interaction.guild is None:
            return
        if not await defer_ephemeral(interaction):
            return
        result = await self._install_shop_panel(interaction.guild)
        if result.ok:
            await send_ephemeral(
                interaction,
                f"{msg.ADM_SHOP_SETUP}\n{result.detail}"
                if "ロール位置警告" in result.detail
                else msg.ADM_SHOP_SETUP,
                persist="ロール位置警告" in result.detail,
            )
        else:
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(detail=result.detail, code="FP-SHOP-SETUP-01"),
                persist=True,
            )

    @question.command(name="list", description="質問箱の一覧（未回答など）")
    @app_commands.describe(status="絞り込み（空なら未回答のみ）")
    @app_commands.choices(
        status=[
            app_commands.Choice(name="pending 未回答", value="pending"),
            app_commands.Choice(name="answered 回答済", value="answered"),
            app_commands.Choice(name="rejected 却下", value="rejected"),
            app_commands.Choice(name="all すべて", value="all"),
        ]
    )
    async def question_list_cmd(
        self,
        interaction: discord.Interaction,
        status: app_commands.Choice[str] | None = None,
    ) -> None:
        if not await self._senior_gate(interaction):
            return
        from fanpoint import questions as qmod

        raw = status.value if status is not None else "pending"
        status_filter = None if raw == "all" else raw
        label = status.name if status is not None else "pending 未回答"
        rows = qmod.list_questions(self.store, status=status_filter, limit=25)
        if not rows:
            await send_ephemeral(
                interaction,
                msg.ADM_QUESTION_LIST_EMPTY.format(status_label=label),
                persist=True,
            )
            return
        from fanpoint.textfmt import fence

        guild = interaction.guild

        def _sender_name(uid: int) -> str | None:
            if guild is None:
                return None
            m = guild.get_member(uid)
            return m.display_name if m is not None else None

        preview = "\n".join(
            qmod.format_question_line(
                r, sender_name=_sender_name(int(r.get("user_id") or 0))
            )
            for r in rows
        )
        await send_ephemeral(
            interaction,
            msg.ADM_QUESTION_LIST.format(
                status_label=label,
                count=len(rows),
                preview_block=fence(preview),
            ),
            persist=True,
        )

    @question.command(name="show", description="質問1件の詳細")
    @app_commands.describe(question_id="質問ID（候補から選択・入力で絞り込み）")
    @app_commands.autocomplete(question_id=_question_id_autocomplete_fn)
    async def question_show_cmd(
        self,
        interaction: discord.Interaction,
        question_id: str,
    ) -> None:
        if not await self._senior_gate(interaction):
            return
        from fanpoint import questions as qmod

        row = qmod.get_question(self.store, question_id)
        if row is None:
            await send_ephemeral(
                interaction,
                msg.ADM_QUESTION_SHOW_NOT_FOUND.format(id=question_id.strip()),
                persist=True,
            )
            return
        guild = interaction.guild

        def _name(uid: int) -> str | None:
            if guild is None or not uid:
                return None
            m = guild.get_member(uid)
            return m.display_name if m is not None else None

        sender_id = int(row.get("user_id") or 0)
        answer_by = row.get("answer_by")
        answer_id = int(answer_by) if answer_by not in (None, "") else 0
        await send_ephemeral(
            interaction,
            qmod.format_question_detail(
                row,
                sender_name=_name(sender_id),
                answerer_name=_name(answer_id),
            ),
            persist=True,
        )

    async def _install_question_panel(self, guild: discord.Guild):
        from bot_perms import format_perm_labels, missing_channel_perm_labels
        from hub.panel_setup import SetupResult

        channel = await self._resolve_setup_text_channel(
            guild, cfg.FANPOINT_QUESTION_CHANNEL_ID
        )
        if channel is None:
            return SetupResult("question", False, "CH未設定／取得失敗（`FP-Q-ENV-01`）")
        if not cfg.FANPOINT_QUESTION_STAFF_CHANNEL_ID or not cfg.FANPOINT_QUESTION_PUBLIC_CHANNEL_ID:
            return SetupResult("question", False, "運営／公開CH未設定（`FP-Q-ENV-01`）")
        missing = missing_channel_perm_labels(channel, *SEND_PANEL)
        if missing:
            return SetupResult(
                "question",
                False,
                f"権限不足 {format_perm_labels(missing)}（`FP-Q-PERM-02`）",
            )
        view = QuestionPanelView()
        panels = self.store.data.setdefault("panels", {})
        old_id = panels.get("question_message_id")
        try:
            from fanpoint.panel_message import edit_or_repost_layout

            sent = await edit_or_repost_layout(
                channel,
                old_message_id=int(old_id) if old_id else None,
                view=view,
            )
            panels["question_message_id"] = sent.id
            self.store.save()
            self.bot.add_view(view)
            return SetupResult("question", True, f"#{channel.name}")
        except Exception:
            logger.exception("質問箱パネル設置に失敗しました code=FP-Q-SETUP-01")
            return SetupResult("question", False, "投稿失敗（`FP-Q-SETUP-01`）")

    @question.command(name="setup", description="質問箱パネルを設置／更新する")
    async def question_setup(self, interaction: discord.Interaction) -> None:
        if not await self._admin_gate(interaction):
            return
        if interaction.guild is None:
            return
        if not await defer_ephemeral(interaction):
            return
        result = await self._install_question_panel(interaction.guild)
        if result.ok:
            await send_ephemeral(interaction, msg.ADM_QUESTION_SETUP)
        else:
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(detail=result.detail, code="FP-Q-SETUP-01"),
                persist=True,
            )

    @shop.command(name="list", description="ショップ商品一覧")
    @app_commands.describe(kind="種別（空なら全部）")
    @app_commands.choices(
        kind=[
            app_commands.Choice(name="color 名前の色", value=shop_catalog.KIND_COLOR),
            app_commands.Choice(name="shoulder 肩書き", value=shop_catalog.KIND_SHOULDER),
            app_commands.Choice(name="seal シール", value=shop_catalog.KIND_SEAL),
        ]
    )
    async def shop_item_list(
        self,
        interaction: discord.Interaction,
        kind: app_commands.Choice[str] | None = None,
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        catalog = shop_catalog.get_catalog()
        rows = catalog.items_by_kind(kind.value) if kind else catalog.items()
        if not rows:
            await send_ephemeral(interaction, msg.ADM_SHOP_ITEM_EMPTY, persist=True)
            return
        lines = [
            shop_catalog.format_item_line(r, compact=True) for r in rows[:40]
        ]
        extra = f"\n…他 {len(rows) - 40} 件" if len(rows) > 40 else ""
        await send_ephemeral(
            interaction,
            msg.ADM_SHOP_ITEM_LIST.format(
                count=len(rows),
                preview="\n".join(lines) + extra,
            ),
            persist=True,
        )

    @shop.command(name="show", description="ショップ商品の詳細")
    @app_commands.describe(item_id="商品ID（候補から選択・入力で絞り込み）")
    @app_commands.autocomplete(item_id=_shop_item_id_autocomplete_fn)
    async def shop_item_show(self, interaction: discord.Interaction, item_id: str) -> None:
        if not await self._admin_gate(interaction):
            return
        item = shop_catalog.get_catalog().get(item_id.strip())
        if item is None:
            await send_ephemeral(
                interaction,
                msg.ADM_SHOP_ITEM_NOT_FOUND.format(id=item_id.strip()),
                persist=True,
            )
            return
        from fanpoint.textfmt import fence

        await send_ephemeral(
            interaction,
            msg.ADM_SHOP_ITEM_SHOW.format(
                detail_block=fence(shop_catalog.format_item_line(item)),
            ),
            persist=True,
        )

    @shop.command(name="add-color", description="名前の色を追加（空ならBotがロール作成）")
    @app_commands.describe(
        label="表示名（新規ロール名にも使う）",
        color="カラーコード（新規作成時必須・例 #FF9900）",
        role="既存色ロールを使う場合（空なら新規作成）",
        price="常設値段（片方だけなら1週間は繰り上げ1/3・両方空なら既定）",
        rental_price="1週間値段（片方だけなら常設は3倍・両方空なら既定）",
        item_id="商品ID（空なら color-<ロールID>）",
        emoji="色の見本絵文字（任意）",
    )
    async def shop_item_add_color(
        self,
        interaction: discord.Interaction,
        label: str,
        color: str | None = None,
        role: discord.Role | None = None,
        price: app_commands.Range[int, 0, 1000000] | None = None,
        rental_price: app_commands.Range[int, 0, 1000000] | None = None,
        item_id: str | None = None,
        emoji: str | None = None,
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        if interaction.guild is None:
            await send_ephemeral(interaction, msg.ADM_FAIL.format(detail="サーバー外では使えない", code="FP-SHOP-ITEM-08"))
            return
        label_s = (label or "").strip()
        if not label_s:
            await send_ephemeral(interaction, msg.ADM_SHOP_ITEM_NEED_LABEL, persist=True)
            return
        if role is None and not await ensure_guild_perms(
            interaction, interaction.guild, "manage_roles", code="FP-SHOP-PERM-02"
        ):
            return
        catalog = shop_catalog.get_catalog()
        label_s = shop_catalog.allocate_unique_label(
            [str(i.get("label") or "") for i in catalog.items_by_kind(shop_catalog.KIND_COLOR)],
            label_s,
            max_len=80,
        )
        explicit = (item_id or "").strip()
        if explicit and catalog.get(explicit):
            await send_ephemeral(interaction, msg.ADM_SHOP_ITEM_DUP.format(id=explicit), persist=True)
            return
        pos_warn: str | None = None
        if role is None:
            color_raw = (color or "").strip()
            if not color_raw:
                await send_ephemeral(interaction, msg.ADM_SHOP_ITEM_NEED_COLOR, persist=True)
                return
            parsed = shop_colors.parse_hex_color(color_raw)
            if isinstance(parsed, str):
                await send_ephemeral(
                    interaction,
                    msg.ADM_SHOP_ITEM_BAD_COLOR.format(detail=parsed),
                    persist=True,
                )
                return
            created = await shop_colors.create_color_role(interaction.guild, label_s, parsed)
            if isinstance(created, str):
                await send_ephemeral(
                    interaction,
                    msg.ADM_SHOP_ITEM_ROLE_CREATE_FAIL.format(detail=created),
                    persist=True,
                )
                return
            role, pos_warn = created
        else:
            pos_warn = await shop_colors.place_color_above_shoulders(interaction.guild, role)
        existing_role = shop_catalog.find_by_role_id(
            catalog, kind=shop_catalog.KIND_COLOR, role_id=role.id
        )
        if existing_role is not None:
            await send_ephemeral(
                interaction,
                msg.ADM_SHOP_ITEM_ROLE_DUP.format(id=existing_role.get("id") or "?"),
                persist=True,
            )
            return
        cid = explicit or shop_catalog.allocate_item_id(catalog, f"color-{role.id}")
        use_price, use_rental = shop_catalog.resolve_perm_rental_prices(
            price=int(price) if price is not None else None,
            rental_price=int(rental_price) if rental_price is not None else None,
            default_perm=cfg.FANPOINT_COLOR_PRICE_DEFAULT,
            default_rental=cfg.FANPOINT_COLOR_RENTAL_PRICE_DEFAULT,
        )
        catalog.upsert(
            {
                "kind": shop_catalog.KIND_COLOR,
                "id": cid[:64],
                "role_id": role.id,
                "price": use_price,
                "rental_price": use_rental,
                "label": label_s[:80],
                "emoji": (emoji or "").strip() or None,
            }
        )
        await self._refresh_shop_panel_safe()
        if pos_warn:
            await send_ephemeral(
                interaction,
                msg.ADM_SHOP_ITEM_ADDED_WARN.format(id=cid[:64], warn=pos_warn),
                persist=True,
            )
        else:
            await send_ephemeral(
                interaction, msg.ADM_SHOP_ITEM_ADDED.format(id=cid[:64]), persist=True
            )

    @shop.command(name="add-shoulder", description="肩書きロールを追加（Botがロール作成）")
    @app_commands.describe(
        label="表示名（ロール名にも使う）",
        price="常設値段（片方だけなら1週間は繰り上げ1/3・両方空なら既定）",
        rental_price="1週間値段（片方だけなら常設は3倍・両方空なら既定）",
        item_id="商品ID（空なら shoulder-<ロールID>）",
        role="既存ロールを使う場合（空なら新規作成）",
    )
    async def shop_item_add_shoulder(
        self,
        interaction: discord.Interaction,
        label: str,
        price: app_commands.Range[int, 0, 1000000] | None = None,
        rental_price: app_commands.Range[int, 0, 1000000] | None = None,
        item_id: str | None = None,
        role: discord.Role | None = None,
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        if interaction.guild is None:
            await send_ephemeral(interaction, msg.ADM_FAIL.format(detail="サーバー外では使えない", code="FP-SHOP-ITEM-08"))
            return
        label_s = (label or "").strip()
        if not label_s:
            await send_ephemeral(interaction, msg.ADM_SHOP_ITEM_NEED_LABEL, persist=True)
            return
        if role is None and not await ensure_guild_perms(
            interaction, interaction.guild, "manage_roles", code="FP-SHOP-PERM-02"
        ):
            return
        catalog = shop_catalog.get_catalog()
        label_s = shop_catalog.allocate_unique_label(
            [
                str(i.get("label") or "")
                for i in catalog.items_by_kind(shop_catalog.KIND_SHOULDER)
            ],
            label_s,
            max_len=80,
        )
        explicit = (item_id or "").strip()
        # ロール作成前に明示IDの重複だけ先に弾く（孤児ロール防止）
        if explicit and catalog.get(explicit):
            await send_ephemeral(interaction, msg.ADM_SHOP_ITEM_DUP.format(id=explicit), persist=True)
            return
        pos_warn: str | None = None
        if role is None:
            created = await shop_shoulders.create_shoulder_role(interaction.guild, label_s)
            if isinstance(created, str):
                await send_ephemeral(
                    interaction,
                    msg.ADM_SHOP_ITEM_ROLE_CREATE_FAIL.format(detail=created),
                    persist=True,
                )
                return
            role, pos_warn = created
        existing_role = shop_catalog.find_by_role_id(
            catalog, kind=shop_catalog.KIND_SHOULDER, role_id=role.id
        )
        if existing_role is not None:
            await send_ephemeral(
                interaction,
                msg.ADM_SHOP_ITEM_ROLE_DUP.format(id=existing_role.get("id") or "?"),
                persist=True,
            )
            return
        # 日本語ラベルの slug は衝突しやすいので、既定はロールID
        cid = explicit or shop_catalog.allocate_item_id(catalog, f"shoulder-{role.id}")
        use_price, use_rental = shop_catalog.resolve_perm_rental_prices(
            price=int(price) if price is not None else None,
            rental_price=int(rental_price) if rental_price is not None else None,
            default_perm=cfg.FANPOINT_SHOULDER_PRICE_DEFAULT,
            default_rental=cfg.FANPOINT_SHOULDER_RENTAL_PRICE_DEFAULT,
        )
        catalog.upsert(
            {
                "kind": shop_catalog.KIND_SHOULDER,
                "id": cid[:64],
                "role_id": role.id,
                "price": use_price,
                "rental_price": use_rental,
                "label": label_s[:80],
            }
        )
        await self._refresh_shop_panel_safe()
        if pos_warn:
            await send_ephemeral(
                interaction,
                msg.ADM_SHOP_ITEM_ADDED_WARN.format(id=cid[:64], warn=pos_warn),
                persist=True,
            )
        else:
            await send_ephemeral(
                interaction, msg.ADM_SHOP_ITEM_ADDED.format(id=cid[:64]), persist=True
            )

    @shop.command(name="edit-color", description="名前の色を編集")
    @app_commands.describe(
        item_id="商品ID（候補から選択・入力で絞り込み）",
        label="表示名",
        price="常設値段（片方だけなら1週間も連動）",
        rental_price="1週間値段（片方だけなら常設も連動）",
        role="色ロール",
        emoji="色の見本絵文字（空で解除）",
    )
    @app_commands.autocomplete(item_id=_shop_item_id_autocomplete_fn)
    async def shop_item_edit_color(
        self,
        interaction: discord.Interaction,
        item_id: str,
        label: str | None = None,
        price: app_commands.Range[int, 0, 1000000] | None = None,
        rental_price: app_commands.Range[int, 0, 1000000] | None = None,
        role: discord.Role | None = None,
        emoji: str | None = None,
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        catalog = shop_catalog.get_catalog()
        cid = item_id.strip()
        item = catalog.get(cid)
        if item is None:
            await send_ephemeral(interaction, msg.ADM_SHOP_ITEM_NOT_FOUND.format(id=cid), persist=True)
            return
        if item.get("kind") != shop_catalog.KIND_COLOR:
            await send_ephemeral(
                interaction,
                msg.ADM_SHOP_ITEM_WRONG_KIND.format(
                    expected=shop_catalog.KIND_COLOR,
                    actual=item.get("kind") or "?",
                ),
                persist=True,
            )
            return
        updated = dict(item)
        if label is not None and label.strip():
            existing = [
                str(i.get("label") or "")
                for i in catalog.items_by_kind(shop_catalog.KIND_COLOR)
                if str(i.get("id") or "") != cid
            ]
            updated["label"] = shop_catalog.allocate_unique_label(
                existing, label.strip()[:80], max_len=80
            )
        if price is not None or rental_price is not None:
            use_price, use_rental = shop_catalog.resolve_perm_rental_prices(
                price=int(price) if price is not None else None,
                rental_price=int(rental_price) if rental_price is not None else None,
                default_perm=int(item.get("price", cfg.FANPOINT_COLOR_PRICE_DEFAULT)),
                default_rental=int(
                    item.get("rental_price", cfg.FANPOINT_COLOR_RENTAL_PRICE_DEFAULT)
                ),
            )
            updated["price"] = use_price
            updated["rental_price"] = use_rental
        if role is not None:
            updated["role_id"] = role.id
        if emoji is not None:
            updated["emoji"] = emoji.strip() or None
        catalog.upsert(updated)
        await send_ephemeral(interaction, msg.ADM_SHOP_ITEM_EDITED.format(id=cid))

    @shop.command(name="edit-shoulder", description="肩書きを編集")
    @app_commands.describe(
        item_id="商品ID（候補から選択・入力で絞り込み）",
        label="表示名",
        price="常設値段（片方だけなら1週間も連動）",
        rental_price="1週間値段（片方だけなら常設も連動）",
        role="肩書きロール",
    )
    @app_commands.autocomplete(item_id=_shop_item_id_autocomplete_fn)
    async def shop_item_edit_shoulder(
        self,
        interaction: discord.Interaction,
        item_id: str,
        label: str | None = None,
        price: app_commands.Range[int, 0, 1000000] | None = None,
        rental_price: app_commands.Range[int, 0, 1000000] | None = None,
        role: discord.Role | None = None,
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        catalog = shop_catalog.get_catalog()
        cid = item_id.strip()
        item = catalog.get(cid)
        if item is None:
            await send_ephemeral(interaction, msg.ADM_SHOP_ITEM_NOT_FOUND.format(id=cid), persist=True)
            return
        if item.get("kind") != shop_catalog.KIND_SHOULDER:
            await send_ephemeral(
                interaction,
                msg.ADM_SHOP_ITEM_WRONG_KIND.format(
                    expected=shop_catalog.KIND_SHOULDER,
                    actual=item.get("kind") or "?",
                ),
                persist=True,
            )
            return
        updated = dict(item)
        if label is not None and label.strip():
            existing = [
                str(i.get("label") or "")
                for i in catalog.items_by_kind(shop_catalog.KIND_SHOULDER)
                if str(i.get("id") or "") != cid
            ]
            updated["label"] = shop_catalog.allocate_unique_label(
                existing, label.strip()[:80], max_len=80
            )
        if price is not None or rental_price is not None:
            use_price, use_rental = shop_catalog.resolve_perm_rental_prices(
                price=int(price) if price is not None else None,
                rental_price=int(rental_price) if rental_price is not None else None,
                default_perm=int(item.get("price", cfg.FANPOINT_SHOULDER_PRICE_DEFAULT)),
                default_rental=int(
                    item.get("rental_price", cfg.FANPOINT_SHOULDER_RENTAL_PRICE_DEFAULT)
                ),
            )
            updated["price"] = use_price
            updated["rental_price"] = use_rental
        if role is not None:
            updated["role_id"] = role.id
        catalog.upsert(updated)
        await send_ephemeral(interaction, msg.ADM_SHOP_ITEM_EDITED.format(id=cid))

    @shop.command(
        name="reprice-defaults",
        description="色・肩書き・シールの値段を現行env既定へ一括上書き",
    )
    @app_commands.describe(confirm="true で実行")
    async def shop_reprice_defaults(
        self, interaction: discord.Interaction, confirm: bool = False
    ) -> None:
        if not await self._senior_gate(interaction):
            return
        if not confirm:
            await send_ephemeral(
                interaction, msg.ADM_SHOP_REPRICE_NEED_CONFIRM, persist=True
            )
            return
        counts = shop_catalog.reprice_to_env_defaults()
        await self._refresh_shop_panel_safe()
        await send_ephemeral(
            interaction,
            msg.ADM_SHOP_REPRICE_OK.format(
                color=counts.get(shop_catalog.KIND_COLOR, 0),
                shoulder=counts.get(shop_catalog.KIND_SHOULDER, 0),
                seal=counts.get(shop_catalog.KIND_SEAL, 0),
            ),
            persist=True,
        )

    @shop.command(name="remove", description="ショップ商品を削除")
    @app_commands.describe(item_id="商品ID（候補から選択・入力で絞り込み）")
    @app_commands.autocomplete(item_id=_shop_item_id_autocomplete_fn)
    async def shop_item_remove(self, interaction: discord.Interaction, item_id: str) -> None:
        if not await self._senior_gate(interaction):
            return
        cid = item_id.strip()
        catalog = shop_catalog.get_catalog()
        existing = catalog.get(cid)
        if existing is None:
            await send_ephemeral(interaction, msg.ADM_SHOP_ITEM_NOT_FOUND.format(id=cid), persist=True)
            return
        if str(existing.get("kind") or "") == shop_catalog.KIND_SEAL:
            from fanpoint import seals as seal_mod
            from fanpoint.storage import get_store

            # シールはファイル・所持・カード装備もまとめて掃除
            before_users = sum(
                1
                for u in (get_store().data.get("users") or {}).values()
                if isinstance(u, dict) and cid in seal_mod.owned_ids(u)
            )
            ok, _code = seal_mod.delete_seal(get_store(), cid)
            if not ok:
                await send_ephemeral(interaction, msg.ADM_SHOP_ITEM_NOT_FOUND.format(id=cid), persist=True)
                return
            await self._refresh_shop_panel_safe()
            await send_ephemeral(
                interaction,
                msg.ADM_SEAL_REMOVE_OK.format(id=cid, users=before_users),
                persist=True,
            )
            return
        if not catalog.remove(cid):
            await send_ephemeral(interaction, msg.ADM_SHOP_ITEM_NOT_FOUND.format(id=cid), persist=True)
            return
        await self._refresh_shop_panel_safe()
        await send_ephemeral(interaction, msg.ADM_SHOP_ITEM_REMOVED.format(id=cid), persist=True)

    poll = app_commands.Group(name="poll", description="デイリーアンケートの管理", parent=fanpoint)

    @poll.command(name="add", description="アンケートプールへ追加する")
    @app_commands.describe(question="質問文", option_a="選択肢A", option_b="選択肢B")
    async def poll_add(
        self,
        interaction: discord.Interaction,
        question: str,
        option_a: str,
        option_b: str,
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        count = polls.add_poll(self.store, question, option_a, option_b)
        await send_ephemeral(interaction, msg.ADM_POLL_ADDED.format(count=count))
        await self._ops_stock_check_safe()

    @poll.command(name="import", description="txt／json 添付でアンケートプールへ一括追加する")
    @app_commands.describe(
        file="txt（質問,A,B）または seed 同形 json",
        dry_run="true=件数確認のみ（未追加）／false=追記",
    )
    async def poll_import(
        self,
        interaction: discord.Interaction,
        file: discord.Attachment,
        dry_run: bool = False,
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        if not await defer_ephemeral(interaction):
            return
        from fanpoint.textfmt import fence

        try:
            raw = await file.read()
        except Exception:
            logger.exception(
                "poll import 添付の読み込みに失敗しました code=FP-POLL-IMPORT-03"
            )
            await send_ephemeral(
                interaction,
                msg.ADM_POLL_IMPORT_FAIL.format(
                    detail="添付を読めなかった",
                    code="FP-POLL-IMPORT-03",
                ),
                persist=True,
            )
            return
        try:
            items = polls.parse_poll_file(file.filename or "polls.txt", raw)
        except polls.PollImportError as e:
            logger.warning(
                "poll import 失敗 code=%s detail=%s",
                e.code,
                e.detail,
            )
            await send_ephemeral(
                interaction,
                msg.ADM_POLL_IMPORT_FAIL.format(detail=e.detail, code=e.code),
                persist=True,
            )
            return
        preview_lines = [f"- {p['question']}" for p in items[:10]]
        preview = "\n".join(preview_lines)
        if dry_run:
            await send_ephemeral(
                interaction,
                msg.ADM_POLL_IMPORT_DRY.format(
                    added=len(items),
                    preview_block=fence(preview),
                ),
                persist=True,
            )
            return
        count = polls.add_polls(self.store, items)
        await send_ephemeral(
            interaction,
            msg.ADM_POLL_IMPORT_OK.format(added=len(items), count=count),
            persist=True,
        )
        await self._ops_stock_check_safe()

    @poll.command(name="list", description="アンケートプールを No 付きで表示する")
    @app_commands.describe(page="ページ（1始まり。No は poll next 用）")
    async def poll_list(
        self,
        interaction: discord.Interaction,
        page: app_commands.Range[int, 1, 9999] = 1,
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        from fanpoint.textfmt import fence

        preview, count, page_n, pages = polls.format_pool_page(self.store, page=int(page))
        forced = polls.get_forced_next(self.store)
        next_line = forced["question"] if forced else "（なし）"
        await send_ephemeral(
            interaction,
            msg.ADM_POLL_LIST.format(
                count=count,
                page=page_n,
                pages=pages,
                next_line=next_line,
                preview_block=fence(preview),
            ),
            persist=True,
        )

    @poll.command(name="next", description="指定 No を次の出題に予約する")
    @app_commands.describe(no="list の No（1始まり）")
    async def poll_next(
        self,
        interaction: discord.Interaction,
        no: app_commands.Range[int, 1, 100000],
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        pool_n = len(self.store.data.get("poll_pool") or [])
        item = polls.set_forced_next(self.store, int(no))
        if item is None:
            await send_ephemeral(
                interaction,
                msg.ADM_POLL_NEXT_FAIL.format(
                    no=int(no),
                    count=pool_n,
                    code="FP-POLL-NEXT-01",
                ),
                persist=True,
            )
            return
        await send_ephemeral(
            interaction,
            msg.ADM_POLL_NEXT_OK.format(no=int(no), question=item["question"]),
            persist=True,
        )

    @poll.command(name="post", description="今すぐアンケートを1問投稿する")
    async def poll_post(self, interaction: discord.Interaction) -> None:
        if not await self._admin_gate(interaction):
            return
        # 権限は _post_daily_poll 内で実行前チェック（defer 前だと 3 秒以内に返せる）
        channel = self.bot.get_channel(cfg.FANPOINT_POLL_CHANNEL_ID or 0)
        if isinstance(channel, discord.TextChannel):
            need = (
                SEND_POLL_EVERYONE
                if cfg.FANPOINT_POLL_MENTION_EVERYONE
                else SEND_POLL
            )
            if not await ensure_channel_perms(
                interaction, channel, *need, code="FP-POLL-PERM-01"
            ):
                return
        await interaction.response.defer(ephemeral=True)
        before = polls.pool_count(self.store)
        ok = await self._post_daily_poll(interaction=interaction)
        after = polls.pool_count(self.store)
        if not ok:
            if before <= 0:
                await send_ephemeral(interaction, msg.ADM_POLL_EMPTY, persist=True)
            # CH／権限／投稿失敗の ephemeral は _post_daily_poll 側で済み
            return
        await send_ephemeral(interaction, msg.ADM_POLL_POSTED.format(count=after))

    @poll.command(name="close", description="進行中のデイリーアンケートを手動で締める")
    async def poll_close(self, interaction: discord.Interaction) -> None:
        if not await self._admin_gate(interaction):
            return
        active = polls.get_active(self.store)
        if not active or active.get("closed"):
            await send_ephemeral(interaction, msg.ADM_POLL_CLOSE_NONE, persist=True)
            return
        day = str(active.get("day") or "—")
        await interaction.response.defer(ephemeral=True)
        await self._close_active_poll()
        await send_ephemeral(
            interaction,
            msg.ADM_POLL_CLOSED.format(day=day),
            persist=True,
        )

    @fanpoint.command(name="ping", description="疎通確認（管理のみ）")
    async def ping_cmd(self, interaction: discord.Interaction) -> None:
        if not await self._admin_gate(interaction):
            return
        latency_ms = int(max(0.0, float(self.bot.latency or 0.0)) * 1000)
        await send_ephemeral(
            interaction,
            msg.ADM_PING_OK.format(latency_ms=latency_ms),
            persist=True,
        )

    @fanpoint.command(name="add", description="手動加点（月間・累計）")
    @app_commands.describe(user="対象", amount="加点（正の整数）")
    async def add_points_cmd(self, interaction: discord.Interaction, user: discord.Member, amount: app_commands.Range[int, 1, 100000]) -> None:
        if not await self._senior_gate(interaction):
            return
        points.add_points(self.store, user.id, int(amount), reason="admin_add")
        await send_ephemeral(interaction, msg.ADM_OK.format(detail=f"{user.mention} に +{amount}"))

    @fanpoint.command(name="remove", description="手動減点（月間・累計）")
    @app_commands.describe(user="対象", amount="減点（正の整数）")
    async def remove_points_cmd(self, interaction: discord.Interaction, user: discord.Member, amount: app_commands.Range[int, 1, 100000]) -> None:
        if not await self._senior_gate(interaction):
            return
        points.add_points(self.store, user.id, -int(amount), reason="admin_remove")
        await send_ephemeral(interaction, msg.ADM_OK.format(detail=f"{user.mention} から -{amount}"))

    @fanpoint.command(name="reset-user", description="指定ユーザーをリセットする（範囲選択）")
    @app_commands.describe(
        user="対象",
        scope="消す範囲（Pt／所持を分割）",
    )
    @app_commands.choices(scope=_RESET_SCOPE_CHOICES)
    async def reset_user_cmd(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
        scope: app_commands.Choice[str],
    ) -> None:
        if not await self._senior_gate(interaction):
            return
        from fanpoint import admin_reset

        scope_v = scope.value  # type: ignore[assignment]
        will_strip = scope_v in {"colors", "shoulders", "shop_roles", "all"}
        if will_strip and interaction.guild is not None:
            if not await ensure_guild_perms(
                interaction, interaction.guild, "manage_roles", code="FP-RESET-PERM-01"
            ):
                return
        summary = admin_reset.reset_one(
            self.store,
            user.id,
            scope=scope_v,  # type: ignore[arg-type]
        )
        extra = _reset_parts_extra(summary)
        if summary.get("strip_colors") or summary.get("strip_shoulders"):
            fails = await admin_reset.apply_role_strip(
                interaction.guild,
                [user.id],
                colors=bool(summary.get("strip_colors")),
                shoulders=bool(summary.get("strip_shoulders")),
            )
            if fails:
                extra += msg.ADM_RESET_ROLE_WARN
        if summary.get("monthly_cleared") or summary.get("total_cleared"):
            self.schedule_rank_refresh()
        await send_ephemeral(
            interaction,
            msg.ADM_RESET_USER_OK.format(user=user.mention, scope=scope.name, extra=extra),
            persist=True,
        )

    @fanpoint.command(name="reset", description="全ユーザーをリセットする（範囲選択）")
    @app_commands.describe(
        scope="消す範囲（Pt／所持を分割）",
        confirm="実行するには true",
    )
    @app_commands.choices(scope=_RESET_SCOPE_CHOICES)
    async def reset_all_cmd(
        self,
        interaction: discord.Interaction,
        scope: app_commands.Choice[str],
        confirm: bool = False,
    ) -> None:
        if not await self._senior_gate(interaction):
            return
        if not confirm:
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(
                    detail="confirm=true を付けて再実行してね",
                    code="FP-RESET-01",
                ),
                persist=True,
            )
            return
        from fanpoint import admin_reset

        scope_v = scope.value  # type: ignore[assignment]
        will_strip = scope_v in {"colors", "shoulders", "shop_roles", "all"}
        if will_strip and interaction.guild is not None:
            if not await ensure_guild_perms(
                interaction, interaction.guild, "manage_roles", code="FP-RESET-PERM-01"
            ):
                return
        result = admin_reset.reset_all(
            self.store,
            scope=scope_v,  # type: ignore[arg-type]
        )
        # サマリ用に flags 相当を1ユーザー分の形へ
        summary = {
            "monthly_cleared": scope_v in {"monthly_pts", "pts", "all"},
            "total_cleared": scope_v in {"total_pts", "pts", "all"},
            "pets_cleared": scope_v in {"pets", "collections", "all"},
            "arts_cleared": scope_v in {"arts", "collections", "all"},
            "seals_cleared": scope_v in {"seals", "collections", "all"},
            "card_cleared": scope_v in {"card", "collections", "all"},
            "colors_cleared": scope_v in {"colors", "shop_roles", "all"},
            "shoulders_cleared": scope_v in {"shoulders", "shop_roles", "all"},
            "omikuji_cleared": scope_v == "all",
            "daily_cleared": scope_v == "all",
            "gacha_cd_cleared": scope_v == "all",
            "question_cd_cleared": scope_v == "all",
        }
        extra = _reset_parts_extra(summary)
        if result.get("strip_colors") or result.get("strip_shoulders"):
            fails = await admin_reset.apply_role_strip(
                interaction.guild,
                list(result.get("user_ids") or []),
                colors=bool(result.get("strip_colors")),
                shoulders=bool(result.get("strip_shoulders")),
            )
            if fails:
                extra += msg.ADM_RESET_ROLE_WARN
        if summary["monthly_cleared"] or summary["total_cleared"]:
            self.schedule_rank_refresh()
        await send_ephemeral(
            interaction,
            msg.ADM_RESET_ALL_OK.format(users=result["users"], scope=scope.name, extra=extra),
            persist=True,
        )

    @fanpoint.command(name="purge", description="テスト／開発データをスコープ単位で一括削除する")
    @app_commands.describe(
        scope="消す種類",
        dry_run="true=件数確認のみ（既定）／false=削除実行",
        confirm="削除実行時は true 必須",
    )
    @app_commands.choices(scope=_PURGE_SCOPE_CHOICES)
    async def purge_cmd(
        self,
        interaction: discord.Interaction,
        scope: app_commands.Choice[str],
        dry_run: bool = True,
        confirm: bool = False,
    ) -> None:
        if not await self._senior_gate(interaction):
            return
        from fanpoint import admin_purge

        scope_v = scope.value  # type: ignore[assignment]
        if dry_run:
            summary = admin_purge.preview(self.store, scope_v)  # type: ignore[arg-type]
            await send_ephemeral(
                interaction,
                msg.ADM_PURGE_DRY.format(
                    scope=scope.name,
                    detail=_purge_detail(summary),
                ),
                persist=True,
            )
            return
        if not confirm:
            await send_ephemeral(
                interaction,
                msg.ADM_PURGE_NEED_CONFIRM,
                persist=True,
            )
            return
        try:
            summary = admin_purge.execute(self.store, scope_v)  # type: ignore[arg-type]
        except Exception:
            logger.exception("purge 実行失敗 code=FP-PURGE-03 scope=%s", scope_v)
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(detail="一括削除に失敗した", code="FP-PURGE-03"),
                persist=True,
            )
            return
        if scope_v in {"users", "all"}:
            self.schedule_rank_refresh()
        # ショップ在庫に効くスコープはパネルの disabled を即反映
        if scope_v in {"pets", "arts", "seals", "shop", "all"}:
            await self._refresh_shop_panel_safe()
        await send_ephemeral(
            interaction,
            msg.ADM_PURGE_OK.format(
                scope=scope.name,
                detail=_purge_detail(summary),
            ),
            persist=True,
        )

    @fanpoint.command(name="show", description="指定ユーザーの点を表示する")
    @app_commands.describe(user="対象メンバー")
    async def show_cmd(self, interaction: discord.Interaction, user: discord.Member) -> None:
        if not await self._senior_gate(interaction):
            return
        from fanpoint import seals as seal_mod

        monthly, total, wallet = points.balances(self.store, user.id)
        u = self.store.user(user.id)
        shop_colors.ensure_color_fields(u)
        shop_shoulders.ensure_shoulder_fields(u)
        pets.ensure_pet_fields(u)
        arts.ensure_art_fields(u)
        seal_mod.ensure_user_seals(u)
        def _equip_text(
            *,
            role_id: int | None,
            mode: str | None,
            find,
        ) -> str:
            if role_id is None:
                return msg.ADM_SHOW_NONE
            item = find(role_id)
            label = item.label if item is not None else str(role_id)
            if mode == "perm":
                mode_s = msg.ADM_SHOW_MODE_PERM
            elif mode == "rental":
                mode_s = msg.ADM_SHOW_MODE_RENTAL
            else:
                return label
            return msg.ADM_SHOW_EQUIP.format(label=label, mode=mode_s)

        color_eq = _equip_text(
            role_id=shop_colors.equipped_id(u),
            mode=shop_colors.equipped_mode(u),
            find=shop_colors.find_item,
        )
        shoulder_eq = _equip_text(
            role_id=shop_shoulders.equipped_id(u),
            mode=shop_shoulders.equipped_mode(u),
            find=shop_shoulders.find_item,
        )
        seal_n = len(seal_mod.owned_ids(u))
        seal_labels = seal_mod.owned_labels(u, limit=8)
        seals_detail = ""
        if seal_labels:
            extra = "…" if seal_n > len(seal_labels) else ""
            seals_detail = msg.ADM_SHOW_SEALS_DETAIL.format(
                labels=", ".join(seal_labels) + extra,
            )
        pc = u.get("profile_card") if isinstance(u.get("profile_card"), dict) else {}
        card_s = msg.ADM_SHOW_CARD_YES if pc.get("created") else msg.ADM_SHOW_CARD_NO
        await send_ephemeral(
            interaction,
            msg.ADM_SHOW.format(
                user=user.mention,
                monthly=monthly,
                total=total,
                wallet=wallet,
                color_eq=color_eq,
                colors_n=len(shop_colors.owned_ids(u)),
                shoulder_eq=shoulder_eq,
                shoulders_n=len(shop_shoulders.owned_ids(u)),
                pets_n=len(pets.owned_records(u)),
                arts_n=len(arts.owned_records(u)),
                seals_n=seal_n,
                seals_detail=seals_detail,
                card=card_s,
                daily=points.format_daily_show(self.store, user.id),
            ),
            persist=True,
        )


    pet = app_commands.Group(name="pet", description="ペット管理", parent=fanpoint)
    art = app_commands.Group(name="art", description="作品ガチャ管理", parent=fanpoint)
    seal = app_commands.Group(name="seal", description="シール管理", parent=fanpoint)

    @pet.command(name="scan", description="ペット画像ディレクトリを再スキャンする")
    async def pet_scan_cmd(self, interaction: discord.Interaction) -> None:
        if not await self._admin_gate(interaction):
            return
        try:
            n = pets.scan_pet_dir()
            await send_ephemeral(
                interaction,
                msg.ADM_PET_SCAN.format(count=n, pool=len(pets.gacha_entries())),
                persist=True,
            )
        except Exception:
            logger.exception("ペット再スキャンに失敗しました code=FP-PET-SCAN-02")
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(detail="スキャンできなかった", code="FP-PET-SCAN-02"),

                persist=True,
            )

    @seal.command(name="add", description="シール画像を追加（1枚またはzip・円形マスク＋シール縁）")
    @app_commands.describe(
        file="画像1枚、または画像入りzip",
        label="表示名（1枚のとき。zip時はファイル名を使う）",
        price="値段（省略時は既定。zip時は全件に適用。gift_only 時は参考値）",
        category="カテゴリ（古参／ゲーム／動物など）",
        gift_only="Trueならショップ非売・/fanpoint seal gift でのみ付与",
    )
    async def seal_add_cmd(
        self,
        interaction: discord.Interaction,
        file: discord.Attachment,
        label: str | None = None,
        price: app_commands.Range[int, 0, 100000] | None = None,
        category: str | None = None,
        gift_only: bool = False,
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        if not await defer_ephemeral(interaction):
            return
        from fanpoint import seals as seal_mod
        from fanpoint.uploads import extract_images_from_attachment

        try:
            raw = await file.read()
        except Exception:
            logger.exception("seal-add 添付の読み込みに失敗しました code=FP-SEAL-ADD-02")
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(detail="添付を読めなかった", code="FP-SEAL-ADD-02"),

                persist=True,
            )
            return
        images, skipped = extract_images_from_attachment(
            raw,
            filename=file.filename or "upload.bin",
            content_type=file.content_type,
            max_files=int(cfg.FANPOINT_SEAL_ADD_MAX_PER_COMMAND),
            max_bytes_each=int(cfg.FANPOINT_PET_MAX_BYTES),
        )
        added_ids: list[str] = []
        single = len(images) == 1
        for name, data in images:
            try:
                item = seal_mod.add_seal_bytes(
                    data,
                    filename=name,
                    label=label if single else None,
                    price=price,
                    category=category or "",
                    gift_only=gift_only,
                )
                added_ids.append(item.id)
            except Exception:
                skipped += 1
                logger.exception("seal-add 1枚の取り込みに失敗しました")
        if not added_ids:
            await send_ephemeral(interaction, msg.ADM_SEAL_ADD_NONE, persist=True)
            return
        ids_s = ", ".join(f"`{i}`" for i in added_ids)
        if skipped:
            text = msg.ADM_SEAL_ADD_PARTIAL.format(count=len(added_ids), skipped=skipped, ids=ids_s)
        else:
            text = msg.ADM_SEAL_ADD_OK.format(count=len(added_ids), ids=ids_s)
        if gift_only:
            text = f"{text}\n付与専用（ショップ非売）"
        if not gift_only:
            await self._refresh_shop_panel_safe()
        await send_ephemeral(interaction, text, persist=True)

    async def _seal_id_autocomplete(
        self,
        interaction: discord.Interaction,
        current: str,
    ) -> list[app_commands.Choice[str]]:
        from fanpoint import seals as seal_mod

        q = (current or "").strip().lower()
        out: list[app_commands.Choice[str]] = []
        for item in seal_mod.list_seals():
            hay = f"{item.id} {item.label} {item.category}".lower()
            if q and q not in hay:
                continue
            mark = "🎁 " if item.gift_only else ""
            out.append(
                app_commands.Choice(
                    name=f"{mark}{item.label} ({item.id})"[:100],
                    value=item.id[:100],
                )
            )
            if len(out) >= 25:
                break
        return out

    @seal.command(name="gift", description="シールを指定ユーザーに付与する（Ptなし・DMなし）")
    @app_commands.describe(
        user="付与先メンバー",
        seal_id="シールID（候補から選択可）",
    )
    @app_commands.autocomplete(seal_id=_seal_id_autocomplete)
    async def seal_gift_cmd(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
        seal_id: str,
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        from fanpoint import seals as seal_mod
        from fanpoint.storage import get_store

        store = get_store()
        ok, code = seal_mod.gift_seal(store, user.id, seal_id.strip())
        if not ok:
            if code == "owned":
                await send_ephemeral(
                    interaction,
                    msg.ADM_SEAL_GIFT_OWNED.format(user=user.mention, id=seal_id.strip()),
                )
            else:
                await send_ephemeral(
                    interaction,
                    msg.ADM_SEAL_GIFT_NOT_FOUND.format(id=seal_id.strip()),
                )
            return
        item = seal_mod.get_seal(seal_id.strip())
        await send_ephemeral(
            interaction,
            msg.ADM_SEAL_GIFT_OK.format(
                label=item.label if item else seal_id,
                id=item.id if item else seal_id.strip(),
                user=user.mention,
            ),
            persist=True,
        )

    @seal.command(name="take", description="指定ユーザーからシール所持を回収する（Pt返還なし）")
    @app_commands.describe(
        user="対象メンバー",
        seal_id="シールID（候補から選択可）",
    )
    @app_commands.autocomplete(seal_id=_seal_id_autocomplete)
    async def seal_take_cmd(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
        seal_id: str,
    ) -> None:
        if not await self._senior_gate(interaction):
            return
        from fanpoint import seals as seal_mod
        from fanpoint.storage import get_store

        store = get_store()
        sid = seal_id.strip()
        ok, code = seal_mod.take_seal(store, user.id, sid)
        if not ok:
            if code == "not_owned":
                await send_ephemeral(
                    interaction,
                    msg.ADM_SEAL_TAKE_NOT_OWNED.format(user=user.mention, id=sid),
                    persist=True,
                )
            else:
                await send_ephemeral(
                    interaction,
                    msg.ADM_SEAL_TAKE_NOT_FOUND.format(id=sid),
                    persist=True,
                )
            return
        item = seal_mod.get_seal(sid)
        await send_ephemeral(
            interaction,
            msg.ADM_SEAL_TAKE_OK.format(
                label=item.label if item else sid,
                id=item.id if item else sid,
                user=user.mention,
            ),
            persist=True,
        )

    @seal.command(name="edit", description="既存シールの表示名・値段・カテゴリ・付与専用を編集")
    @app_commands.describe(
        seal_id="シールID",
        label="表示名",
        price="値段（付与専用でも参考値として残せる）",
        category="カテゴリ",
        gift_only="True=付与専用／False=ショップ購入可",
    )
    @app_commands.autocomplete(seal_id=_seal_id_autocomplete)
    async def seal_edit_cmd(
        self,
        interaction: discord.Interaction,
        seal_id: str,
        label: str | None = None,
        price: app_commands.Range[int, 0, 100000] | None = None,
        category: str | None = None,
        gift_only: bool | None = None,
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        from fanpoint import seals as seal_mod

        if label is None and price is None and category is None and gift_only is None:
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(detail="変える項目が無いよ", code="FP-SEAL-EDIT-02"),

            )
            return
        item = seal_mod.update_seal(
            seal_id.strip(),
            label=label,
            price=int(price) if price is not None else None,
            category=category,
            gift_only=gift_only,
        )
        if item is None:
            await send_ephemeral(
                interaction,
                msg.ADM_SEAL_EDIT_NOT_FOUND.format(id=seal_id.strip()),
            )
            return
        gift_s = msg.ADM_SEAL_GIFT_FLAG_ON if item.gift_only else msg.ADM_SEAL_GIFT_FLAG_OFF
        await send_ephemeral(
            interaction,
            msg.ADM_SEAL_EDIT_OK.format(
                id=item.id,
                label=item.label,
                price=item.price,
                gift=gift_s,
            ),
        )

    @seal.command(name="remove", description="シールをカタログ・ファイル・全所持から削除")
    @app_commands.describe(seal_id="シールID")
    @app_commands.autocomplete(seal_id=_seal_id_autocomplete)
    async def seal_remove_cmd(
        self,
        interaction: discord.Interaction,
        seal_id: str,
    ) -> None:
        if not await self._senior_gate(interaction):
            return
        from fanpoint import seals as seal_mod
        from fanpoint.storage import get_store

        store = get_store()
        sid = seal_id.strip()
        before_users = sum(
            1
            for u in (store.data.get("users") or {}).values()
            if isinstance(u, dict) and sid in seal_mod.owned_ids(u)
        )
        ok, _code = seal_mod.delete_seal(store, sid)
        if not ok:
            await send_ephemeral(interaction, msg.ADM_SEAL_REMOVE_NOT_FOUND.format(id=sid), persist=True)
            return
        await self._refresh_shop_panel_safe()
        await send_ephemeral(
            interaction,
            msg.ADM_SEAL_REMOVE_OK.format(id=sid, users=before_users),
            persist=True,
        )

    @pet.command(name="add", description="画像1枚またはzipを待機へ（Discord添付は約20MBまで）")
    @app_commands.describe(
        file="画像1枚または画像入りzip（Discord添付の上限は約20MB）",
        title="表示名（単枚、またはzip全件に同じ名前）",
        title_from_filename="True=zip内の各ファイル名を表示名にする／False=付けない（既定）",
    )
    async def pet_add_cmd(
        self,
        interaction: discord.Interaction,
        file: discord.Attachment,
        title: str | None = None,
        title_from_filename: bool = False,
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        if not await defer_ephemeral(interaction):
            return
        from fanpoint.gacha_filename import resolve_title_for_add
        from fanpoint.uploads import extract_images_from_attachment

        try:
            raw = await file.read()
        except Exception:
            logger.exception("pet-add 添付の読み込みに失敗しました code=FP-PET-ADD-02")
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(detail="添付を読めなかった", code="FP-PET-ADD-02"),

                persist=True,
            )
            return
        images, skipped = extract_images_from_attachment(
            raw,
            filename=file.filename or "upload.bin",
            content_type=file.content_type,
            max_files=int(cfg.FANPOINT_PET_ADD_MAX_PER_COMMAND),
            max_bytes_each=int(cfg.FANPOINT_PET_MAX_BYTES),
        )
        added_ids: list[str] = []
        from_zip = (file.filename or "").lower().endswith(".zip")
        for name, data in images:
            try:
                item_title = resolve_title_for_add(
                    source_filename=name,
                    title=title,
                    title_from_filename=bool(title_from_filename),
                    from_zip=from_zip,
                )
                entry = pets.add_waiting_bytes(
                    data,
                    filename=name,
                    content_type=None,
                    title=item_title,
                )
                added_ids.append(entry.id)
            except ValueError:
                skipped += 1
            except Exception:
                skipped += 1
                logger.exception("pet-add 1枚の取り込みに失敗しました")
        waiting_n = len(pets.waiting_entries())
        if not added_ids:
            await send_ephemeral(interaction, msg.ADM_PET_ADD_NONE, persist=True)
            return
        ids_s = ", ".join(f"`{i}`" for i in added_ids)
        if skipped:
            text = msg.ADM_PET_ADD_PARTIAL.format(
                count=len(added_ids),
                skipped=skipped,
                waiting=waiting_n,
                ids=ids_s,
            )
        else:
            text = msg.ADM_PET_ADD_OK.format(
                count=len(added_ids),
                waiting=waiting_n,
                ids=ids_s,
            )
        await send_ephemeral(interaction, text, persist=True)
        await self._ops_stock_check_safe()

    @pet.command(name="list", description="ガチャ側／待機のペットをポラロイド枠付きで1枚ずつ表示する")
    @app_commands.describe(scope="一覧の対象")
    @app_commands.choices(
        scope=[
            app_commands.Choice(name="gacha ガチャ側", value="gacha"),
            app_commands.Choice(name="waiting 待機", value="waiting"),
        ]
    )
    async def pet_list_cmd(
        self,
        interaction: discord.Interaction,
        scope: app_commands.Choice[str] | None = None,
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        key = (scope.value if scope else "gacha")
        if not await defer_ephemeral(interaction):
            return
        try:
            await _send_admin_pet_list(interaction, scope=key, page=0)
        except Exception:
            logger.exception("pet-list に失敗しました code=FP-PET-LIST-01")
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(detail="一覧を出せなかった", code="FP-PET-LIST-01"),
            )


    @pet.command(name="show", description="指定IDのペットをポラロイド枠付きで表示する")
    @app_commands.describe(pet_id="ID（候補から選択・入力で絞り込み）")
    @app_commands.autocomplete(pet_id=_pet_id_autocomplete_fn)
    async def pet_show_cmd(self, interaction: discord.Interaction, pet_id: str) -> None:
        if not await self._admin_gate(interaction):
            return
        pid = (pet_id or "").strip()
        entry = pets.get_entry(pid)
        if entry is None:
            await send_ephemeral(interaction, msg.ADM_PET_NOT_FOUND.format(id=pid), persist=True)
            return
        if not await defer_ephemeral(interaction):
            return
        from fanpoint.timeutil import format_iso_ymd_hm

        text = msg.ADM_PET_SHOW.format(
            id=entry.id,
            label=entry.label(),
            state=_admin_state_label(entry),
            file=entry.file,
            queued=format_iso_ymd_hm(entry.queued_at, empty="-"),
            promoted=format_iso_ymd_hm(entry.promoted_at, empty="-"),
            save_until=pets.format_save_until_ja(entry.save_until) if entry.save_until else "-",
            owners=len(pets.owners_of(self.store, entry.id)),
        )
        file = await asyncio.to_thread(pets.album_attachment, entry)
        if file is not None:
            await send_ephemeral(interaction, text, file=file, persist=True)
        else:
            await send_ephemeral(interaction, text + "\n（ファイルなし）", persist=True)

    @pet.command(name="promote", description="待機からガチャへ手動投入する")
    @app_commands.describe(
        count="投入枚数（省略時: 月次枠あり＝残枠／skip_monthly＝待機すべて）",
        skip_monthly="True=当月の月次枠を消費しない（初回一括用。既定 False）",
    )
    async def pet_promote_cmd(
        self,
        interaction: discord.Interaction,
        count: app_commands.Range[int, 1, 100] | None = None,
        skip_monthly: bool = False,
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        result = pets.promote_from_waiting(
            self.store,
            count=int(count) if count else None,
            consume_quota=not bool(skip_monthly),
        )
        text = _format_promote_result(result)
        if result.retired_ids:
            fails = await self._notify_pet_save_until(result.retired_ids, result.save_until_iso)
            if fails:
                text += f"\nDM失敗 {fails} 件"
        if result.promoted_ids or result.retired_ids:
            await self._refresh_shop_panel_safe()
        if result.promoted_ids:
            from fanpoint.gacha_announce import announce_pool_update

            await announce_pool_update(
                self.bot,
                pool="pet",
                source="promote",
                promoted_count=len(result.promoted_ids),
            )
        await send_ephemeral(interaction, text, persist=True)

    @pet.command(name="retire", description="ガチャ側から排出し保存期限フローへ")
    @app_commands.describe(pet_id="ID（候補から選択・入力で絞り込み）")
    @app_commands.autocomplete(pet_id=_pet_id_autocomplete_fn)
    async def pet_retire_cmd(self, interaction: discord.Interaction, pet_id: str) -> None:
        if not await self._admin_gate(interaction):
            return
        pid = (pet_id or "").strip()
        result = pets.retire_pet(self.store, pid)
        if result.mode == "missing":
            await send_ephemeral(interaction, msg.ADM_PET_NOT_FOUND.format(id=pid), persist=True)
            return
        if result.mode == "not_gacha":
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(
                    detail="待機中は retire じゃなく削除を使ってね",
                    code="FP-PET-RETIRE-01",
                ),

                persist=True,
            )
            return
        if result.mode == "deleted":
            await self._delete_pet_dms(pets.take_dm_records_for_pets([pid]))
            await self._refresh_shop_panel_safe()
            await send_ephemeral(interaction, msg.ADM_PET_RETIRE_DELETED.format(id=pid))
            return
        if result.mode == "already":
            await send_ephemeral(
                interaction,
                msg.ADM_PET_RETIRE_ALREADY.format(
                    id=pid,
                    until=pets.format_save_until_ja(result.save_until_iso),
                ),
                persist=True,
            )
            return
        fails = await self._notify_pet_save_until([pid], result.save_until_iso)
        text = msg.ADM_PET_RETIRE_OK.format(
            id=pid,
            until=pets.format_save_until_ja(result.save_until_iso),
            owners=len(result.owner_ids),
        )
        if fails:
            text += f"\nDM失敗 {fails} 件"
        await self._refresh_shop_panel_safe()
        await send_ephemeral(interaction, text, persist=True)

    @pet.command(name="delete", description="ペットを削除する（所持者ありは force 必須）")
    @app_commands.describe(
        pet_id="ID（候補から選択・入力で絞り込み）",
        force="保存期限中・所持者ありの即削除",
    )
    @app_commands.autocomplete(pet_id=_pet_id_autocomplete_fn)
    async def pet_delete_cmd(
        self,
        interaction: discord.Interaction,
        pet_id: str,
        force: bool = False,
    ) -> None:
        if not await self._senior_gate(interaction):
            return
        pid = (pet_id or "").strip()
        result = pets.delete_pet(self.store, pid, force=force)
        if result.mode == "missing":
            await send_ephemeral(interaction, msg.ADM_PET_NOT_FOUND.format(id=pid), persist=True)
            return
        if result.mode == "need_force":
            await send_ephemeral(
                interaction,
                msg.ADM_PET_DELETE_NEED_FORCE.format(
                    id=pid,
                    owners=len(result.owner_ids),
                    until=pets.format_save_until_ja(result.save_until_iso),
                ),
                persist=True,
            )
            return
        if result.mode == "save_until":
            fails = await self._notify_pet_save_until([pid], result.save_until_iso)
            text = msg.ADM_PET_DELETE_SAVE.format(
                id=pid,
                until=pets.format_save_until_ja(result.save_until_iso),
                owners=len(result.owner_ids),
            )
            if fails:
                text += f"\nDM失敗 {fails} 件"
            await self._refresh_shop_panel_safe()
            await send_ephemeral(interaction, text, persist=True)
            return
        await self._delete_pet_dms(pets.take_dm_records_for_pets([pid]))
        await self._refresh_shop_panel_safe()
        await send_ephemeral(interaction, msg.ADM_PET_DELETE_OK.format(id=pid), persist=True)

    @pet.command(name="stats", description="ペットプールの統計を表示する")
    async def pet_stats_cmd(self, interaction: discord.Interaction) -> None:
        if not await self._admin_gate(interaction):
            return
        st = pets.stats()
        await send_ephemeral(
            interaction,
            msg.ADM_PET_STATS.format(
                gacha=st.gacha,
                waiting=st.waiting,
                save_until=st.save_until,
                month=st.promote_month,
                used=st.promote_used,
                max=cfg.FANPOINT_PET_MONTHLY_PROMOTE_MAX,
                remaining=st.promote_remaining,
                dm_fail=st.dm_fail_count,
            ),
            persist=True,
        )

    @pet.command(name="take", description="指定ユーザーからペット所持を回収する（プールは残す）")
    @app_commands.describe(
        user="対象メンバー",
        pet_id="ID（候補から選択・入力で絞り込み）",
    )
    @app_commands.autocomplete(pet_id=_pet_id_autocomplete_fn)
    async def pet_take_cmd(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
        pet_id: str,
    ) -> None:
        if not await self._senior_gate(interaction):
            return
        pid = (pet_id or "").strip()
        ok, code = pets.take_from_user(self.store, user.id, pid)
        if not ok:
            await send_ephemeral(
                interaction,
                msg.ADM_PET_TAKE_NOT_OWNED.format(user=user.mention, id=pid),
                persist=True,
            )
            return
        await send_ephemeral(
            interaction,
            msg.ADM_PET_TAKE_OK.format(id=pid, user=user.mention),
            persist=True,
        )

    @art.command(name="scan", description="作品ディレクトリを再スキャンする")
    async def art_scan_cmd(self, interaction: discord.Interaction) -> None:
        if not await self._admin_gate(interaction):
            return
        try:
            orphans = arts.scan_art_dir()
            await send_ephemeral(
                interaction,
                msg.ADM_ART_SCAN.format(orphans=orphans, pool=len(arts.gacha_entries())),
                persist=True,
            )
        except Exception:
            logger.exception("絵再スキャンに失敗しました code=FP-ART-SCAN-02")
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(detail="スキャンできなかった", code="FP-ART-SCAN-02"),
                persist=True,
            )

    @art.command(name="add", description="作品を1枚またはzipで待機へ（Discord添付は約20MBまで）")
    @app_commands.describe(
        user="作者（必須。匿名でも内部記録用）",
        file="画像1枚または画像入りzip（Discord添付の上限は約20MB）",
        title="タイトル（単枚、またはzip全件に同じタイトル）",
        title_from_filename="True=zip内の各ファイル名をタイトルにする／False=付けない（既定）",
        anonymous="True=公開・ガチャ結果を匿名表示（既定 False）",
    )
    async def art_add_cmd(
        self,
        interaction: discord.Interaction,
        user: discord.User | discord.Member,
        file: discord.Attachment,
        title: str | None = None,
        title_from_filename: bool = False,
        anonymous: bool = False,
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        if user.id <= 0:
            await send_ephemeral(interaction, msg.ADM_ART_ADD_NEED_USER, persist=True)
            return
        if not await defer_ephemeral(interaction):
            return
        from fanpoint.gacha_filename import resolve_title_for_add
        from fanpoint.uploads import extract_images_from_attachment

        try:
            raw = await file.read()
        except Exception:
            logger.exception("art-add 添付の読み込みに失敗しました code=FP-ART-ADD-02")
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(detail="添付を読めなかった", code="FP-ART-ADD-02"),
                persist=True,
            )
            return
        images, skipped = extract_images_from_attachment(
            raw,
            filename=file.filename or "upload.bin",
            content_type=file.content_type,
            max_files=int(cfg.FANPOINT_ART_ADD_MAX_PER_COMMAND),
            max_bytes_each=int(cfg.FANPOINT_ART_MAX_BYTES),
        )
        added_ids: list[str] = []
        from_zip = (file.filename or "").lower().endswith(".zip")
        for name, data in images:
            try:
                item_title = resolve_title_for_add(
                    source_filename=name,
                    title=title,
                    title_from_filename=bool(title_from_filename),
                    from_zip=from_zip,
                )
                entry = arts.add_waiting_bytes(
                    data,
                    filename=name,
                    content_type=None,
                    author_id=user.id,
                    title=item_title,
                    anonymous=bool(anonymous),
                )
                added_ids.append(entry.id)
            except ValueError:
                skipped += 1
            except Exception:
                skipped += 1
                logger.exception("art-add 1枚の取り込みに失敗しました")
        waiting_n = len(arts.waiting_entries())
        if not added_ids:
            await send_ephemeral(interaction, msg.ADM_ART_ADD_NONE, persist=True)
            return
        ids_s = ", ".join(f"`{i}`" for i in added_ids)
        author = await self._author_display_name(user.id)
        visibility = (
            msg.ADM_ART_VISIBILITY_ANON
            if anonymous
            else msg.ADM_ART_VISIBILITY_NAMED
        )
        if skipped:
            text = msg.ADM_ART_ADD_PARTIAL.format(
                count=len(added_ids),
                author=author,
                visibility=visibility,
                skipped=skipped,
                waiting=waiting_n,
                ids=ids_s,
            )
        else:
            text = msg.ADM_ART_ADD_OK.format(
                count=len(added_ids),
                author=author,
                visibility=visibility,
                waiting=waiting_n,
                ids=ids_s,
            )
        await send_ephemeral(interaction, text, persist=True)
        await self._ops_stock_check_safe()

    @art.command(name="list", description="ガチャ側／待機の作品をポラロイド枠付きで1枚ずつ表示する")
    @app_commands.describe(scope="一覧の対象")
    @app_commands.choices(
        scope=[
            app_commands.Choice(name="gacha ガチャ側", value="gacha"),
            app_commands.Choice(name="waiting 待機", value="waiting"),
        ]
    )
    async def art_list_cmd(
        self,
        interaction: discord.Interaction,
        scope: app_commands.Choice[str] | None = None,
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        key = (scope.value if scope else "gacha")
        if not await defer_ephemeral(interaction):
            return
        try:
            await _send_admin_art_list(interaction, scope=key, page=0, cog=self)
        except Exception:
            logger.exception("art-list に失敗しました code=FP-ART-LIST-01")
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(detail="一覧を出せなかった", code="FP-ART-LIST-01"),
            )

    @art.command(name="show", description="指定IDの作品をポラロイド枠付きで表示する")
    @app_commands.describe(art_id="ID（候補から選択・入力で絞り込み）")
    @app_commands.autocomplete(art_id=_art_id_autocomplete_fn)
    async def art_show_cmd(self, interaction: discord.Interaction, art_id: str) -> None:
        if not await self._admin_gate(interaction):
            return
        aid = (art_id or "").strip()
        entry = arts.get_entry(aid)
        if entry is None:
            await send_ephemeral(interaction, msg.ADM_ART_NOT_FOUND.format(id=aid), persist=True)
            return
        if not await defer_ephemeral(interaction):
            return
        author = await self._author_display_name(entry.author_id)
        from fanpoint.timeutil import format_iso_ymd_hm

        text = msg.ADM_ART_SHOW.format(
            id=entry.id,
            label=entry.label(),
            author=author,
            author_id=entry.author_id,
            visibility=(
                msg.ADM_ART_VISIBILITY_ANON
                if arts.is_anonymous(entry)
                else msg.ADM_ART_VISIBILITY_NAMED
            ),
            state=_admin_art_state_label(entry),
            file=entry.file,
            queued=format_iso_ymd_hm(entry.queued_at, empty="-"),
            promoted=format_iso_ymd_hm(entry.promoted_at, empty="-"),
            save_until=arts.format_save_until_ja(entry.save_until) if entry.save_until else "-",
            owners=len(arts.owners_of(self.store, entry.id)),
        )
        # 枠はユーザー向けと同じ（匿名なら「作者：匿名」。実名は本文キャプション側）
        public_name = (
            msg.MSG_ART_AUTHOR_ANON if arts.is_anonymous(entry) else author
        )
        frame_author = arts.frame_author_caption(entry, display_name=public_name)
        file = await asyncio.to_thread(
            lambda: arts.album_attachment(entry, author=frame_author)
        )
        if file is not None:
            await send_ephemeral(interaction, text, file=file, persist=True)
        else:
            await send_ephemeral(interaction, text + "\n（ファイルなし）", persist=True)

    @art.command(name="submit-show", description="作品募集1件の詳細（匿名でも送信者を表示）")
    @app_commands.describe(submission_id="募集ID（候補から選択・入力で絞り込み）")
    @app_commands.autocomplete(submission_id=_art_submit_id_autocomplete_fn)
    async def art_submit_show_cmd(
        self,
        interaction: discord.Interaction,
        submission_id: str,
    ) -> None:
        if not isinstance(interaction.user, discord.Member) or not art_submits.can_review_member(
            interaction.user
        ):
            await send_ephemeral(interaction, msg.ADM_ART_SUBMIT_SHOW_DENIED, persist=True)
            return
        row = art_submits.get_submission(self.store, submission_id)
        if row is None:
            await send_ephemeral(
                interaction,
                msg.ADM_ART_SUBMIT_SHOW_NOT_FOUND.format(id=submission_id.strip()),
                persist=True,
            )
            return
        guild = interaction.guild

        def _name(uid: int) -> str | None:
            if guild is None or not uid:
                return None
            m = guild.get_member(uid)
            return m.display_name if m is not None else None

        sender_id = int(row.get("user_id") or 0)
        reviewed_by = row.get("reviewed_by")
        reviewer_id = int(reviewed_by) if reviewed_by not in (None, "") else 0
        await send_ephemeral(
            interaction,
            art_submits.format_submission_detail(
                row,
                sender_name=_name(sender_id),
                reviewer_name=_name(reviewer_id),
            ),
            persist=True,
        )

    @art.command(name="edit", description="作品のタイトル・作者・公開匿名を編集する")
    @app_commands.describe(
        art_id="ID（候補から選択・入力で絞り込み）",
        title="タイトル（空文字で #ID に戻す）",
        user="作者",
        anonymous="公開・ガチャ結果の匿名表示（省略時は変更なし）",
    )
    @app_commands.autocomplete(art_id=_art_id_autocomplete_fn)
    async def art_edit_cmd(
        self,
        interaction: discord.Interaction,
        art_id: str,
        title: str | None = None,
        user: discord.User | discord.Member | None = None,
        anonymous: bool | None = None,
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        aid = (art_id or "").strip()
        if title is None and user is None and anonymous is None:
            await send_ephemeral(interaction, msg.ADM_ART_EDIT_NOOP, persist=True)
            return
        entry = arts.get_entry(aid)
        if entry is None:
            await send_ephemeral(interaction, msg.ADM_ART_EDIT_NOT_FOUND.format(id=aid), persist=True)
            return
        if title is not None:
            entry = arts.set_display_name(aid, title)
            if entry is None:
                await send_ephemeral(interaction, msg.ADM_ART_EDIT_NOT_FOUND.format(id=aid), persist=True)
                return
        if user is not None:
            entry = arts.set_author(aid, user.id)
            if entry is None:
                await send_ephemeral(interaction, msg.ADM_ART_EDIT_NOT_FOUND.format(id=aid), persist=True)
                return
        if anonymous is not None:
            entry = arts.set_anonymous(aid, bool(anonymous))
            if entry is None:
                await send_ephemeral(interaction, msg.ADM_ART_EDIT_NOT_FOUND.format(id=aid), persist=True)
                return
        author = await self._author_display_name(entry.author_id)
        await send_ephemeral(
            interaction,
            msg.ADM_ART_EDIT_OK.format(
                id=entry.id,
                label=entry.label(),
                author=author,
                visibility=(
                    msg.ADM_ART_VISIBILITY_ANON
                    if arts.is_anonymous(entry)
                    else msg.ADM_ART_VISIBILITY_NAMED
                ),
            ),
            persist=True,
        )

    @art.command(name="promote", description="待機からガチャへ手動投入する")
    @app_commands.describe(
        count="投入枚数（省略時: 月次枠あり＝残枠／skip_monthly＝待機すべて）",
        skip_monthly="True=当月の月次枠を消費しない（初回一括用。既定 False）",
    )
    async def art_promote_cmd(
        self,
        interaction: discord.Interaction,
        count: app_commands.Range[int, 1, 100] | None = None,
        skip_monthly: bool = False,
    ) -> None:
        if not await self._admin_gate(interaction):
            return
        result = arts.promote_from_waiting(
            self.store,
            count=int(count) if count else None,
            consume_quota=not bool(skip_monthly),
        )
        text = _format_art_promote_result(result)
        if result.retired_ids:
            fails = await self._notify_art_save_until(result.retired_ids, result.save_until_iso)
            if fails:
                text += f"\nDM失敗 {fails} 件"
        if result.promoted_ids or result.retired_ids:
            await self._refresh_shop_panel_safe()
        if result.promoted_ids:
            from fanpoint.gacha_announce import announce_pool_update

            await announce_pool_update(
                self.bot,
                pool="art",
                source="promote",
                promoted_count=len(result.promoted_ids),
            )
        await send_ephemeral(interaction, text, persist=True)

    @art.command(name="retire", description="ガチャ側から排出し保存期限フローへ")
    @app_commands.describe(art_id="ID（候補から選択・入力で絞り込み）")
    @app_commands.autocomplete(art_id=_art_id_autocomplete_fn)
    async def art_retire_cmd(self, interaction: discord.Interaction, art_id: str) -> None:
        if not await self._admin_gate(interaction):
            return
        aid = (art_id or "").strip()
        result = arts.retire_art(self.store, aid)
        if result.mode == "missing":
            await send_ephemeral(interaction, msg.ADM_ART_NOT_FOUND.format(id=aid), persist=True)
            return
        if result.mode == "not_gacha":
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(
                    detail="待機中は retire じゃなく削除を使ってね",
                    code="FP-ART-RETIRE-01",
                ),
                persist=True,
            )
            return
        if result.mode == "deleted":
            await self._delete_art_dms(arts.take_dm_records_for_arts([aid]))
            await self._refresh_shop_panel_safe()
            await send_ephemeral(interaction, msg.ADM_ART_RETIRE_DELETED.format(id=aid))
            return
        if result.mode == "already":
            await send_ephemeral(
                interaction,
                msg.ADM_ART_RETIRE_ALREADY.format(
                    id=aid,
                    until=arts.format_save_until_ja(result.save_until_iso),
                ),
                persist=True,
            )
            return
        fails = await self._notify_art_save_until([aid], result.save_until_iso)
        text = msg.ADM_ART_RETIRE_OK.format(
            id=aid,
            until=arts.format_save_until_ja(result.save_until_iso),
            owners=len(result.owner_ids),
        )
        if fails:
            text += f"\nDM失敗 {fails} 件"
        await self._refresh_shop_panel_safe()
        await send_ephemeral(interaction, text, persist=True)

    @art.command(name="delete", description="作品を削除する（所持者ありは force 必須）")
    @app_commands.describe(
        art_id="ID（候補から選択・入力で絞り込み）",
        force="保存期限中・所持者ありの即削除",
    )
    @app_commands.autocomplete(art_id=_art_id_autocomplete_fn)
    async def art_delete_cmd(
        self,
        interaction: discord.Interaction,
        art_id: str,
        force: bool = False,
    ) -> None:
        if not await self._senior_gate(interaction):
            return
        aid = (art_id or "").strip()
        result = arts.delete_art(self.store, aid, force=force)
        if result.mode == "missing":
            await send_ephemeral(interaction, msg.ADM_ART_NOT_FOUND.format(id=aid), persist=True)
            return
        if result.mode == "need_force":
            await send_ephemeral(
                interaction,
                msg.ADM_ART_DELETE_NEED_FORCE.format(
                    id=aid,
                    owners=len(result.owner_ids),
                    until=arts.format_save_until_ja(result.save_until_iso),
                ),
                persist=True,
            )
            return
        if result.mode == "save_until":
            fails = await self._notify_art_save_until([aid], result.save_until_iso)
            text = msg.ADM_ART_DELETE_SAVE.format(
                id=aid,
                until=arts.format_save_until_ja(result.save_until_iso),
                owners=len(result.owner_ids),
            )
            if fails:
                text += f"\nDM失敗 {fails} 件"
            await self._refresh_shop_panel_safe()
            await send_ephemeral(interaction, text, persist=True)
            return
        await self._delete_art_dms(arts.take_dm_records_for_arts([aid]))
        await self._refresh_shop_panel_safe()
        await send_ephemeral(interaction, msg.ADM_ART_DELETE_OK.format(id=aid), persist=True)

    @art.command(name="stats", description="作品ガチャプールの統計を表示する")
    async def art_stats_cmd(self, interaction: discord.Interaction) -> None:
        if not await self._admin_gate(interaction):
            return
        st = arts.stats()
        await send_ephemeral(
            interaction,
            msg.ADM_ART_STATS.format(
                gacha=st.gacha,
                waiting=st.waiting,
                save_until=st.save_until,
                month=st.promote_month,
                used=st.promote_used,
                max=cfg.FANPOINT_ART_MONTHLY_PROMOTE_MAX,
                remaining=st.promote_remaining,
                dm_fail=st.dm_fail_count,
            ),
            persist=True,
        )

    @art.command(name="take", description="指定ユーザーから作品所持を回収する（プールは残す）")
    @app_commands.describe(
        user="対象メンバー",
        art_id="ID（候補から選択・入力で絞り込み）",
    )
    @app_commands.autocomplete(art_id=_art_id_autocomplete_fn)
    async def art_take_cmd(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
        art_id: str,
    ) -> None:
        if not await self._senior_gate(interaction):
            return
        aid = (art_id or "").strip()
        ok, code = arts.take_from_user(self.store, user.id, aid)
        if not ok:
            await send_ephemeral(
                interaction,
                msg.ADM_ART_TAKE_NOT_OWNED.format(user=user.mention, id=aid),
                persist=True,
            )
            return
        await send_ephemeral(
            interaction,
            msg.ADM_ART_TAKE_OK.format(id=aid, user=user.mention),
            persist=True,
        )

    debug = app_commands.Group(
        name="debug",
        description="開発・検証用（HUB_ALLOW_DEBUG=1 が必要）",
        parent=fanpoint,
    )

    @debug.command(name="simulate-month-end", description="月初相当を即時実行（履歴＋ペット月次）")
    @app_commands.describe(dry_run="true なら投稿・投入せず件数だけ表示")
    async def simulate_month_end_cmd(
        self,
        interaction: discord.Interaction,
        dry_run: bool = True,
    ) -> None:
        if not await self._debug_gate(interaction):
            return
        waiting_n = len(pets.waiting_entries())
        remaining = pets.remaining_promote_quota()
        will = min(waiting_n, remaining)
        art_waiting_n = len(arts.waiting_entries())
        art_remaining = arts.remaining_promote_quota()
        art_will = min(art_waiting_n, art_remaining)
        if dry_run:
            await send_ephemeral(
                interaction,
                (
                    msg.ADM_PET_SIM_DRY.format(waiting=waiting_n, remaining=remaining, will=will)
                    + "\n"
                    + "作品: 待機 {waiting} 枚／今月残枠 {remaining} 枚 → 投入予定 {will} 枚".format(
                        waiting=art_waiting_n,
                        remaining=art_remaining,
                        will=art_will,
                    )
                ),
                persist=True,
            )
            return
        if not await defer_ephemeral(interaction):
            return
        await self._month_rollover_if_needed()
        result = await self._run_pet_monthly_promote()
        art_result = await self._run_art_monthly_promote()
        from fanpoint.textfmt import fence

        detail = (
            f"ペット: {_format_promote_result(result)}\n"
            f"作品: {_format_art_promote_result(art_result)}"
        )
        await send_ephemeral(
            interaction,
            msg.ADM_PET_SIM_OK.format(detail_block=fence(detail)),
            persist=True,
        )

    @debug.command(name="inbox-import", description="fanpoint_inbox を取り込む（dry_run 可）")
    @app_commands.describe(dry_run="true=確認のみ／false=取込＋成功ファイル削除")
    async def inbox_import_cmd(
        self,
        interaction: discord.Interaction,
        dry_run: bool = True,
    ) -> None:
        if not await self._debug_gate(interaction):
            return
        from fanpoint import inbox_import
        from fanpoint.textfmt import fence

        if not await defer_ephemeral(interaction):
            return
        result = inbox_import.import_inbox(self.store, dry_run=dry_run)
        lines = [
            f"dry_run={dry_run}",
            f"pets={len(result.pets_ok)} promoted={result.pets_promoted}",
            f"arts={len(result.arts_ok)} promoted={result.arts_promoted}",
            f"seals={len(result.seals_ok)}",
            f"skipped={len(result.skipped)} deleted={result.deleted_files}",
        ]
        if result.skipped:
            lines.append("skip:")
            lines.extend(result.skipped[:20])
        await send_ephemeral(
            interaction,
            msg.ADM_OK.format(detail=fence("\n".join(lines))),
            persist=True,
        )
        if not dry_run:
            await self._ops_stock_check_safe()

    @debug.command(
        name="run-launch-cutover",
        description="本番切替ジョブを即時実行（危険・confirm 必須）",
    )
    @app_commands.describe(confirm="true で実行", force="済フラグを無視して再実行")
    async def run_launch_cutover_cmd(
        self,
        interaction: discord.Interaction,
        confirm: bool = False,
        force: bool = False,
    ) -> None:
        if not await self._debug_gate(interaction):
            return
        if not confirm:
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(
                    detail="confirm=true が必要",
                    code="FP-LAUNCH-03",
                ),
                persist=True,
            )
            return
        from fanpoint import launch_cutover
        from fanpoint.textfmt import fence

        if not await defer_ephemeral(interaction):
            return

        async def _post_history() -> None:
            mk = ranking.snapshot_current_month(self.store)
            err = await self._post_history(mk)
            if err:
                logger.warning("debug 切替履歴: %s", err)

        result = await launch_cutover.run_launch_cutover(
            self.store,
            guild=interaction.guild,
            post_history=_post_history,
            refresh_panels=self._refresh_panels_after_cutover,
            force=force,
        )
        inbox = result.inbox
        detail = (
            f"ran={result.ran} reason={result.reason}\n"
            f"users_reset={result.users_reset} history={result.history}\n"
            f"pets={len(inbox.pets_ok) if inbox else 0} "
            f"arts={len(inbox.arts_ok) if inbox else 0} "
            f"seals={len(inbox.seals_ok) if inbox else 0}"
        )
        await send_ephemeral(
            interaction,
            msg.ADM_OK.format(detail=fence(detail)),
            persist=True,
        )

    @debug.command(name="color-migrate", description="既存の色ロール所持をショップ所持へ取り込む")
    async def color_migrate_cmd(self, interaction: discord.Interaction) -> None:
        if not await self._debug_gate(interaction):
            return
        if not shop_colors.color_items():
            await send_ephemeral(interaction, msg.ADM_COLOR_NONE, persist=True)
            return
        if interaction.guild is None:
            await send_ephemeral(
                interaction,
                msg.ADM_FAIL.format(
                    detail="サーバー外では実行できないよ",
                    code="FP-COLOR-MIG-01",
                ),

                persist=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        try:
            await interaction.guild.chunk()
        except Exception:
            logger.debug("color-migrate: chunk スキップ")
        count = shop_colors.run_migration(self.store, interaction.guild)
        await send_ephemeral(
            interaction,
            msg.ADM_COLOR_MIGRATE.format(count=count),
            persist=True,
        )

    @debug.command(name="grant-all", description="指定ユーザーに所持を一括付与（リセット検証用）")
    @app_commands.describe(
        user="対象",
        monthly="月間の下限（既存より低ければ底上げ）",
        total="累計の下限（既存より低ければ底上げ）",
        pet_limit="付与するガチャ側ペットの上限（空なら全件）",
    )
    async def grant_all_cmd(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
        monthly: app_commands.Range[int, 0, 100000] = 100,
        total: app_commands.Range[int, 0, 1000000] = 500,
        pet_limit: app_commands.Range[int, 0, 500] | None = None,
    ) -> None:
        if not await self._debug_gate(interaction):
            return
        from fanpoint import admin_debug

        summary = admin_debug.grant_all(
            self.store,
            user.id,
            monthly=int(monthly),
            total=int(total),
            pet_limit=int(pet_limit) if pet_limit is not None else None,
        )
        self.schedule_rank_refresh()
        await send_ephemeral(
            interaction,
            msg.ADM_DEBUG_GRANT_ALL_OK.format(
                user=user.mention,
                monthly=summary["monthly"],
                total=summary["total"],
                wallet=summary["wallet"],
                seals_added=summary["seals_added"],
                seals_total=summary["seals_total"],
                pets_added=summary["pets_added"],
                pets_total=summary["pets_total"],
                arts_added=summary["arts_added"],
                arts_total=summary["arts_total"],
                colors_added=summary["colors_added"],
                colors_total=summary["colors_total"],
                shoulders_added=summary["shoulders_added"],
                shoulders_total=summary["shoulders_total"],
                card=(
                    msg.ADM_DEBUG_GRANT_CARD_ON
                    if summary["card_touched"]
                    else msg.ADM_DEBUG_GRANT_CARD_SKIP
                ),
            ),
            persist=True,
        )

    @debug.command(name="clear-omikuji", description="おみくじ当日分を消し再引き可能にする")
    @app_commands.describe(user="対象")
    async def clear_omikuji_cmd(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
    ) -> None:
        if not await self._debug_gate(interaction):
            return
        from fanpoint import admin_debug

        admin_debug.clear_omikuji(self.store, user.id)
        await send_ephemeral(
            interaction,
            msg.ADM_DEBUG_CLEAR_OMIKUJI.format(user=user.mention),
            persist=True,
        )

    @debug.command(name="clear-daily", description="日次キャップ（雑談・情報・VC等）をクリアする")
    @app_commands.describe(user="対象")
    async def clear_daily_cmd(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
    ) -> None:
        if not await self._debug_gate(interaction):
            return
        from fanpoint import admin_debug

        admin_debug.clear_daily(self.store, user.id)
        await send_ephemeral(
            interaction,
            msg.ADM_DEBUG_CLEAR_DAILY.format(user=user.mention),
            persist=True,
        )

    @debug.command(name="clear-gacha-cooldown", description="ペットガチャ冷却を解除する")
    @app_commands.describe(user="対象")
    async def clear_gacha_cooldown_cmd(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
    ) -> None:
        if not await self._debug_gate(interaction):
            return
        from fanpoint import admin_debug

        admin_debug.clear_gacha_cooldown(user.id)
        await send_ephemeral(
            interaction,
            msg.ADM_DEBUG_CLEAR_GACHA_CD.format(user=user.mention),
            persist=True,
        )

    @debug.command(name="clear-art-gacha-cooldown", description="作品ガチャ冷却を解除する")
    @app_commands.describe(user="対象")
    async def clear_art_gacha_cooldown_cmd(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
    ) -> None:
        if not await self._debug_gate(interaction):
            return
        from fanpoint import admin_debug

        admin_debug.clear_art_gacha_cooldown(user.id)
        await send_ephemeral(
            interaction,
            msg.ADM_DEBUG_CLEAR_ART_GACHA_CD.format(user=user.mention),
            persist=True,
        )

    @debug.command(name="clear-question-cooldown", description="質問箱の再送冷却を解除する")
    @app_commands.describe(user="対象")
    async def clear_question_cooldown_cmd(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
    ) -> None:
        if not await self._debug_gate(interaction):
            return
        from fanpoint import admin_debug

        admin_debug.clear_question_cooldown(self.store, user.id)
        await send_ephemeral(
            interaction,
            msg.ADM_DEBUG_CLEAR_QUESTION_CD.format(user=user.mention),
            persist=True,
        )

    @debug.command(
        name="clear-question-free",
        description="旧・質問初回無料フラグを消す（現行は毎回課金）",
    )
    @app_commands.describe(user="対象")
    async def clear_question_free_cmd(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
    ) -> None:
        if not await self._debug_gate(interaction):
            return
        from fanpoint import admin_debug

        admin_debug.clear_question_free(self.store, user.id)
        await send_ephemeral(
            interaction,
            msg.ADM_DEBUG_CLEAR_QUESTION_FREE.format(user=user.mention),
            persist=True,
        )

    @debug.command(name="grant-balance", description="残Ptだけ加算または下限まで底上げする")
    @app_commands.describe(
        user="対象",
        amount="加算量（mode=add）または下限（mode=floor）",
        mode="add=加算／floor=下限まで底上げ",
    )
    @app_commands.choices(
        mode=[
            app_commands.Choice(name="add 加算", value="add"),
            app_commands.Choice(name="floor 下限まで底上げ", value="floor"),
        ]
    )
    async def grant_balance_cmd(
        self,
        interaction: discord.Interaction,
        user: discord.Member,
        amount: app_commands.Range[int, 0, 1000000],
        mode: app_commands.Choice[str] | None = None,
    ) -> None:
        if not await self._debug_gate(interaction):
            return
        from fanpoint import admin_debug

        mode_v = mode.value if mode is not None else "add"
        summary = admin_debug.grant_balance(
            self.store, user.id, int(amount), mode=mode_v
        )
        await send_ephemeral(
            interaction,
            msg.ADM_DEBUG_GRANT_BALANCE_OK.format(
                user=user.mention,
                mode=mode_v,
                before=summary["before"],
                after=summary["after"],
                delta=summary["delta"],
            ),
            persist=True,
        )

    @debug.command(name="explain", description="ユーザー内訳またはメッセージ加点判定を表示する")
    @app_commands.describe(
        user="対象メンバー（内訳）",
        message_id="対象メッセージID（加点判定）",
        channel="メッセージがあるCH（省略時は実行CH）",
    )
    async def explain_cmd(
        self,
        interaction: discord.Interaction,
        user: discord.Member | None = None,
        message_id: str | None = None,
        channel: discord.TextChannel | None = None,
    ) -> None:
        if not await self._debug_gate(interaction):
            return
        from fanpoint import admin_explain

        mid_raw = (message_id or "").strip()
        if user is None and not mid_raw:
            await send_ephemeral(interaction, msg.ADM_EXPLAIN_NEED_TARGET, persist=True)
            return
        parts: list[str] = []
        if user is not None:
            parts.append(admin_explain.explain_user(self.store, user.id))
        if mid_raw:
            try:
                mid = int(mid_raw)
            except ValueError:
                await send_ephemeral(
                    interaction,
                    msg.ADM_FAIL.format(detail="message_id が不正", code="FP-DEBUG-EXPLAIN-02"),
                    persist=True,
                )
                return
            message = None
            fetch_ch: discord.abc.Messageable | None = channel or interaction.channel
            if fetch_ch is not None and hasattr(fetch_ch, "fetch_message"):
                try:
                    message = await fetch_ch.fetch_message(mid)  # type: ignore[union-attr]
                except discord.HTTPException:
                    message = None
            if message is None:
                await send_ephemeral(interaction, msg.ADM_EXPLAIN_MSG_FETCH_FAIL, persist=True)
                return
            kind = _kind_for_channel(message.channel)
            content = (message.content or "").strip()
            has_attach = bool(message.attachments)
            sticker_only = bool(message.stickers) and not content and not has_attach
            empty = sticker_only or (not content and not has_attach)
            author_member = (
                message.author if isinstance(message.author, discord.Member) else None
            )
            excluded = _excluded(author_member)
            daily = points.ensure_daily(self.store.user(message.author.id))
            detail = admin_explain.explain_message_scoring(
                kind=kind,
                author_bot=bool(message.author.bot),
                excluded=excluded,
                empty_or_sticker_only=empty,
                is_thread=isinstance(message.channel, discord.Thread),
                daily=daily,
            )
            from fanpoint.textfmt import fence

            parts.append(
                msg.ADM_EXPLAIN_MSG_HEADER.format(
                    message_id=mid,
                    kind=kind or "—",
                    detail_block=fence(detail),
                )
            )
        await send_ephemeral(interaction, "\n\n".join(parts), persist=True)

    @debug.command(name="seed-rank", description="ランキング検証用に点を一括投入する")
    @app_commands.describe(
        count="人数（実在優先・不足分は仮想ID）",
        monthly_max="月間獲得の乱数上限",
        total_max="累計獲得の乱数上限（月間以上）",
        clear_first="既存シードを先に消す",
    )
    async def seed_rank_cmd(
        self,
        interaction: discord.Interaction,
        count: app_commands.Range[int, 1, 500] = 100,
        monthly_max: app_commands.Range[int, 1, 100000] = 500,
        total_max: app_commands.Range[int, 1, 1000000] = 2000,
        clear_first: bool = True,
    ) -> None:
        if not await self._debug_gate(interaction):
            return
        from fanpoint import admin_seed

        guild = interaction.guild
        member_ids: list[int] = []
        if guild is not None:
            try:
                await guild.chunk()
            except Exception:
                logger.debug("seed-rank: chunk スキップ")
            member_ids = [
                m.id for m in guild.members if not m.bot and not _excluded(m)
            ]
        summary = admin_seed.seed_rank(
            self.store,
            member_ids=member_ids,
            count=int(count),
            monthly_max=int(monthly_max),
            total_max=int(total_max),
            clear_first=bool(clear_first),
        )
        self.schedule_rank_refresh()
        await send_ephemeral(
            interaction,
            msg.ADM_DEBUG_SEED_RANK_OK.format(**summary),
            persist=True,
        )

    @debug.command(name="clear-seed", description="seed-rank で入れた検証データを消す")
    async def clear_seed_cmd(self, interaction: discord.Interaction) -> None:
        if not await self._debug_gate(interaction):
            return
        from fanpoint import admin_seed

        if not admin_seed.seed_user_ids(self.store):
            await send_ephemeral(interaction, msg.ADM_DEBUG_CLEAR_SEED_EMPTY, persist=True)
            return
        summary = admin_seed.clear_seed(self.store)
        self.schedule_rank_refresh()
        await send_ephemeral(
            interaction,
            msg.ADM_DEBUG_CLEAR_SEED_OK.format(**summary),
            persist=True,
        )

    async def _admin_gate(self, interaction: discord.Interaction) -> bool:
        if not cfg.FANPOINT_ENABLED:
            await send_ephemeral(interaction, msg.ADM_DISABLED)
            return False
        if not isinstance(interaction.user, discord.Member) or not _is_admin(interaction.user):
            await send_ephemeral(interaction, msg.ADM_NOT_ADMIN)
            return False
        return True

    async def _senior_gate(self, interaction: discord.Interaction) -> bool:
        """削除・個人情報・purge。上位ロール必須。"""
        if not await self._admin_gate(interaction):
            return False
        if not isinstance(interaction.user, discord.Member) or not _is_senior(interaction.user):
            await send_ephemeral(interaction, msg.ADM_NOT_SENIOR, persist=True)
            return False
        return True

    async def _debug_gate(self, interaction: discord.Interaction) -> bool:
        if not await self._admin_gate(interaction):
            return False
        if not is_hub_debug_allowed():
            await send_ephemeral(interaction, msg.ADM_DEBUG_DISABLED, persist=True)
            return False
        return True


def _scope_label(scope: str) -> str:
    return msg.ADM_PET_SCOPE_WAITING if scope == "waiting" else msg.ADM_PET_SCOPE_GACHA


def _admin_state_label(entry: pets.PetEntry) -> str:
    if entry.state == pets.STATE_WAITING:
        return msg.ADM_PET_STATE_WAITING
    if entry.state == pets.STATE_SAVE_UNTIL:
        return msg.ADM_PET_STATE_SAVE.format(until=pets.format_save_until_ja(entry.save_until))
    return msg.ADM_PET_STATE_GACHA


def _format_promote_result(result: pets.PromoteResult) -> str:
    if result.error == "waiting_empty" and not result.promoted_ids:
        return msg.ADM_PET_PROMOTE_EMPTY
    if result.error == "quota_exhausted" and not result.promoted_ids:
        return msg.ADM_PET_PROMOTE_QUOTA
    retire_part = ""
    if result.retired_ids:
        retire_part = msg.ADM_PET_PROMOTE_RETIRE.format(
            retired=len(result.retired_ids),
            until=pets.format_save_until_ja(result.save_until_iso),
        )
    return msg.ADM_PET_PROMOTE_OK.format(
        promoted=len(result.promoted_ids),
        retire_part=retire_part,
        remaining=result.remaining_quota,
    )


ADMIN_GACHA_LIST_PAGE_SIZE = 25


def _admin_list_chunk(pool: list, page: int) -> tuple[list, int, int]:
    """1ページ最大25件。page は0始まり。"""
    if not pool:
        return [], 0, 0
    pages = (len(pool) + ADMIN_GACHA_LIST_PAGE_SIZE - 1) // ADMIN_GACHA_LIST_PAGE_SIZE
    page = max(0, min(int(page), pages - 1))
    start = page * ADMIN_GACHA_LIST_PAGE_SIZE
    return pool[start : start + ADMIN_GACHA_LIST_PAGE_SIZE], page, pages


def _pet_entry_in_pool(pool: list, pet_id: str | None):
    if not pet_id:
        return None
    for entry in pool:
        if entry.id == pet_id:
            return entry
    return None


async def _send_admin_pet_list(
    interaction: discord.Interaction,
    *,
    scope: str,
    page: int,
    selected_id: str | None = None,
) -> None:
    pool = pets.admin_pool_entries(scope)
    scope_ja = _scope_label(scope)
    if not pool:
        await send_ephemeral(
            interaction,
            msg.ADM_PET_LIST_EMPTY.format(scope=scope_ja),
            persist=True,
        )
        return
    chunk, page, pages = _admin_list_chunk(pool, page)
    entry = _pet_entry_in_pool(chunk, selected_id) or chunk[0]
    caption = msg.ADM_PET_LIST_CAPTION.format(
        scope=scope_ja,
        page=page + 1,
        pages=pages,
        total=len(pool),
        id=entry.id,
        label=entry.label(),
        state=_admin_state_label(entry),
        file=entry.file,
        extra="",
    )
    view = _AdminPetListView(
        scope=scope,
        page=page,
        pages=pages,
        chunk=chunk,
        pet_id=entry.id,
    )
    kwargs: dict = {"persist": True, "view": view}
    file = await asyncio.to_thread(pets.album_attachment, entry)
    if file is not None:
        kwargs["file"] = file
    await send_ephemeral(interaction, caption, **kwargs)


async def _edit_admin_pet_list(
    interaction: discord.Interaction,
    *,
    scope: str,
    page: int,
    selected_id: str | None = None,
) -> None:
    pool = pets.admin_pool_entries(scope)
    scope_ja = _scope_label(scope)
    if not pool:
        await interaction.edit_original_response(
            content=msg.ADM_PET_LIST_EMPTY.format(scope=scope_ja),
            attachments=[],
            view=None,
        )
        return
    chunk, page, pages = _admin_list_chunk(pool, page)
    entry = _pet_entry_in_pool(chunk, selected_id) or chunk[0]
    caption = msg.ADM_PET_LIST_CAPTION.format(
        scope=scope_ja,
        page=page + 1,
        pages=pages,
        total=len(pool),
        id=entry.id,
        label=entry.label(),
        state=_admin_state_label(entry),
        file=entry.file,
        extra="",
    )
    view = _AdminPetListView(
        scope=scope,
        page=page,
        pages=pages,
        chunk=chunk,
        pet_id=entry.id,
    )
    file = await asyncio.to_thread(pets.album_attachment, entry)
    attachments = [file] if file is not None else []
    await interaction.edit_original_response(
        content=caption,
        attachments=attachments,
        view=view,
    )


class _PetRenameModal(discord.ui.Modal):
    def __init__(self, *, pet_id: str, scope: str, page: int) -> None:
        super().__init__(title=msg.ADM_PET_RENAME_TITLE)
        self.pet_id = pet_id
        self.scope = scope
        self.page = page
        self.name_input = discord.ui.TextInput(
            label=msg.ADM_PET_RENAME_LABEL,
            required=False,
            max_length=40,
            placeholder=msg.ADM_PET_RENAME_PH,
        )
        self.add_item(self.name_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        entry = pets.set_display_name(self.pet_id, str(self.name_input.value or ""))
        if entry is None:
            await send_ephemeral(interaction, msg.ADM_PET_NOT_FOUND.format(id=self.pet_id))
            return
        await send_ephemeral(
            interaction,
            msg.ADM_PET_RENAME_OK.format(id=entry.id, label=entry.label()),
        )
        try:
            if interaction.message is not None:
                await _edit_admin_pet_list(
                    interaction,
                    scope=self.scope,
                    page=self.page,
                    selected_id=self.pet_id,
                )
        except Exception:
            pass


class _AdminPetListView(discord.ui.View):
    def __init__(
        self,
        *,
        scope: str,
        page: int,
        pages: int,
        chunk: list,
        pet_id: str,
    ) -> None:
        super().__init__(timeout=300)
        self.scope = scope
        self.page = page
        self.pet_id = pet_id
        options = [
            discord.SelectOption(
                label=f"{e.id} {e.label()}"[:100],
                value=e.id,
                default=e.id == pet_id,
            )
            for e in chunk
        ]
        select = discord.ui.Select(
            placeholder=msg.ADM_PET_LIST_SELECT_PH,
            min_values=1,
            max_values=1,
            options=options,
            row=0,
        )
        prev_btn = discord.ui.Button(
            label=msg.MSG_BTN_PET_PREV,
            style=discord.ButtonStyle.secondary,
            disabled=page <= 0,
            row=1,
        )
        next_btn = discord.ui.Button(
            label=msg.MSG_BTN_PET_NEXT,
            style=discord.ButtonStyle.secondary,
            disabled=page >= pages - 1,
            row=1,
        )
        rename_btn = discord.ui.Button(
            label=msg.ADM_PET_BTN_RENAME,
            style=discord.ButtonStyle.primary,
            row=2,
        )
        delete_btn = discord.ui.Button(
            label=msg.ADM_PET_BTN_DELETE,
            style=discord.ButtonStyle.danger,
            row=2,
        )

        async def _pick(interaction: discord.Interaction) -> None:
            if not await ack_component(interaction):
                return
            chosen = select.values[0] if select.values else self.pet_id
            await _edit_admin_pet_list(
                interaction,
                scope=self.scope,
                page=self.page,
                selected_id=chosen,
            )

        async def _prev(interaction: discord.Interaction) -> None:
            if not await ack_component(interaction):
                return
            await _edit_admin_pet_list(interaction, scope=self.scope, page=self.page - 1)

        async def _next(interaction: discord.Interaction) -> None:
            if not await ack_component(interaction):
                return
            await _edit_admin_pet_list(interaction, scope=self.scope, page=self.page + 1)

        async def _rename(interaction: discord.Interaction) -> None:
            await interaction.response.send_modal(
                _PetRenameModal(pet_id=self.pet_id, scope=self.scope, page=self.page)
            )

        async def _delete(interaction: discord.Interaction) -> None:
            if not await ack_component(interaction):
                return
            store = get_store()
            result = pets.delete_pet(store, self.pet_id, force=False)
            cog = interaction.client.get_cog("FanpointCog")
            if result.mode == "missing":
                await send_ephemeral(
                    interaction,
                    msg.ADM_PET_NOT_FOUND.format(id=self.pet_id),
                    persist=True,
                )
                return
            if result.mode == "need_force":
                await send_ephemeral(
                    interaction,
                    msg.ADM_PET_DELETE_NEED_FORCE.format(
                        id=self.pet_id,
                        owners=len(result.owner_ids),
                        until=pets.format_save_until_ja(result.save_until_iso),
                    ),
                    persist=True,
                )
                return
            if result.mode == "save_until" and isinstance(cog, FanpointCog):
                fails = await cog._notify_pet_save_until([self.pet_id], result.save_until_iso)
                text = msg.ADM_PET_DELETE_SAVE.format(
                    id=self.pet_id,
                    until=pets.format_save_until_ja(result.save_until_iso),
                    owners=len(result.owner_ids),
                )
                if fails:
                    text += f"\nDM失敗 {fails} 件"
                await cog._refresh_shop_panel_safe()
                await send_ephemeral(interaction, text, persist=True)
                await _edit_admin_pet_list(
                    interaction, scope=self.scope, page=self.page, selected_id=self.pet_id
                )
                return
            if isinstance(cog, FanpointCog):
                await cog._delete_pet_dms(pets.take_dm_records_for_pets([self.pet_id]))
                await cog._refresh_shop_panel_safe()
            await send_ephemeral(
                interaction,
                msg.ADM_PET_DELETE_OK.format(id=self.pet_id),
                persist=True,
            )
            await _edit_admin_pet_list(interaction, scope=self.scope, page=self.page)

        select.callback = _pick  # type: ignore[method-assign]
        prev_btn.callback = _prev  # type: ignore[method-assign]
        next_btn.callback = _next  # type: ignore[method-assign]
        rename_btn.callback = _rename  # type: ignore[method-assign]
        delete_btn.callback = _delete  # type: ignore[method-assign]
        self.add_item(select)
        self.add_item(prev_btn)
        self.add_item(next_btn)
        self.add_item(rename_btn)
        self.add_item(delete_btn)


def _art_scope_label(scope: str) -> str:
    return msg.ADM_ART_SCOPE_WAITING if scope == "waiting" else msg.ADM_ART_SCOPE_GACHA


def _admin_art_state_label(entry: arts.ArtEntry) -> str:
    if entry.state == arts.STATE_WAITING:
        return msg.ADM_ART_STATE_WAITING
    if entry.state == arts.STATE_SAVE_UNTIL:
        return msg.ADM_ART_STATE_SAVE.format(until=arts.format_save_until_ja(entry.save_until))
    return msg.ADM_ART_STATE_GACHA


def _format_art_promote_result(result: arts.PromoteResult) -> str:
    if result.error == "waiting_empty" and not result.promoted_ids:
        return msg.ADM_ART_PROMOTE_EMPTY
    if result.error == "quota_exhausted" and not result.promoted_ids:
        return msg.ADM_ART_PROMOTE_QUOTA
    retire_part = ""
    if result.retired_ids:
        retire_part = msg.ADM_ART_PROMOTE_RETIRE.format(
            retired=len(result.retired_ids),
            until=arts.format_save_until_ja(result.save_until_iso),
        )
    return msg.ADM_ART_PROMOTE_OK.format(
        promoted=len(result.promoted_ids),
        retire_part=retire_part,
        remaining=result.remaining_quota,
    )


async def _art_author_for_list(cog: FanpointCog | None, author_id: int) -> str:
    if cog is None:
        return msg.MSG_ART_AUTHOR_UNKNOWN
    return await cog._author_display_name(author_id)


def _art_entry_in_pool(pool: list, art_id: str | None):
    if not art_id:
        return None
    for entry in pool:
        if entry.id == art_id:
            return entry
    return None


async def _send_admin_art_list(
    interaction: discord.Interaction,
    *,
    scope: str,
    page: int,
    cog: FanpointCog | None = None,
    selected_id: str | None = None,
) -> None:
    pool = arts.admin_pool_entries(scope)
    scope_ja = _art_scope_label(scope)
    if not pool:
        await send_ephemeral(
            interaction,
            msg.ADM_ART_LIST_EMPTY.format(scope=scope_ja),
            persist=True,
        )
        return
    chunk, page, pages = _admin_list_chunk(pool, page)
    entry = _art_entry_in_pool(chunk, selected_id) or chunk[0]
    author = await _art_author_for_list(cog, entry.author_id)
    caption = msg.ADM_ART_LIST_CAPTION.format(
        scope=scope_ja,
        page=page + 1,
        pages=pages,
        total=len(pool),
        id=entry.id,
        label=entry.label(),
        author=author,
        visibility=(
            msg.ADM_ART_VISIBILITY_ANON
            if arts.is_anonymous(entry)
            else msg.ADM_ART_VISIBILITY_NAMED
        ),
        state=_admin_art_state_label(entry),
        file=entry.file,
        extra="",
    )
    view = _AdminArtListView(
        scope=scope,
        page=page,
        pages=pages,
        chunk=chunk,
        art_id=entry.id,
    )
    kwargs: dict = {"persist": True, "view": view}
    public_name = msg.MSG_ART_AUTHOR_ANON if arts.is_anonymous(entry) else author
    frame_author = arts.frame_author_caption(entry, display_name=public_name)
    file = await asyncio.to_thread(
        lambda: arts.album_attachment(entry, author=frame_author)
    )
    if file is not None:
        kwargs["file"] = file
    await send_ephemeral(interaction, caption, **kwargs)


async def _edit_admin_art_list(
    interaction: discord.Interaction,
    *,
    scope: str,
    page: int,
    selected_id: str | None = None,
) -> None:
    pool = arts.admin_pool_entries(scope)
    scope_ja = _art_scope_label(scope)
    if not pool:
        await interaction.edit_original_response(
            content=msg.ADM_ART_LIST_EMPTY.format(scope=scope_ja),
            attachments=[],
            view=None,
        )
        return
    chunk, page, pages = _admin_list_chunk(pool, page)
    entry = _art_entry_in_pool(chunk, selected_id) or chunk[0]
    cog = interaction.client.get_cog("FanpointCog")
    author = await _art_author_for_list(
        cog if isinstance(cog, FanpointCog) else None, entry.author_id
    )
    caption = msg.ADM_ART_LIST_CAPTION.format(
        scope=scope_ja,
        page=page + 1,
        pages=pages,
        total=len(pool),
        id=entry.id,
        label=entry.label(),
        visibility=(
            msg.ADM_ART_VISIBILITY_ANON
            if arts.is_anonymous(entry)
            else msg.ADM_ART_VISIBILITY_NAMED
        ),
        author=author,
        state=_admin_art_state_label(entry),
        file=entry.file,
        extra="",
    )
    view = _AdminArtListView(
        scope=scope,
        page=page,
        pages=pages,
        chunk=chunk,
        art_id=entry.id,
    )
    public_name = msg.MSG_ART_AUTHOR_ANON if arts.is_anonymous(entry) else author
    frame_author = arts.frame_author_caption(entry, display_name=public_name)
    file = await asyncio.to_thread(
        lambda: arts.album_attachment(entry, author=frame_author)
    )
    attachments = [file] if file is not None else []
    await interaction.edit_original_response(
        content=caption,
        attachments=attachments,
        view=view,
    )


class _ArtRenameModal(discord.ui.Modal):
    def __init__(self, *, art_id: str, scope: str, page: int) -> None:
        super().__init__(title=msg.ADM_ART_RENAME_TITLE)
        self.art_id = art_id
        self.scope = scope
        self.page = page
        self.name_input = discord.ui.TextInput(
            label=msg.ADM_ART_RENAME_LABEL,
            required=False,
            max_length=40,
            placeholder=msg.ADM_ART_RENAME_PH,
        )
        self.add_item(self.name_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        entry = arts.set_display_name(self.art_id, str(self.name_input.value or ""))
        if entry is None:
            await send_ephemeral(interaction, msg.ADM_ART_NOT_FOUND.format(id=self.art_id))
            return
        await send_ephemeral(
            interaction,
            msg.ADM_ART_RENAME_OK.format(id=entry.id, label=entry.label()),
        )
        try:
            if interaction.message is not None:
                await _edit_admin_art_list(
                    interaction,
                    scope=self.scope,
                    page=self.page,
                    selected_id=self.art_id,
                )
        except Exception:
            pass


class _AdminArtListView(discord.ui.View):
    def __init__(
        self,
        *,
        scope: str,
        page: int,
        pages: int,
        chunk: list,
        art_id: str,
    ) -> None:
        super().__init__(timeout=300)
        self.scope = scope
        self.page = page
        self.art_id = art_id
        options = [
            discord.SelectOption(
                label=f"{e.id} {e.label()}"[:100],
                value=e.id,
                default=e.id == art_id,
            )
            for e in chunk
        ]
        select = discord.ui.Select(
            placeholder=msg.ADM_ART_LIST_SELECT_PH,
            min_values=1,
            max_values=1,
            options=options,
            row=0,
        )
        prev_btn = discord.ui.Button(
            label=msg.MSG_BTN_ART_PREV,
            style=discord.ButtonStyle.secondary,
            disabled=page <= 0,
            row=1,
        )
        next_btn = discord.ui.Button(
            label=msg.MSG_BTN_ART_NEXT,
            style=discord.ButtonStyle.secondary,
            disabled=page >= pages - 1,
            row=1,
        )
        rename_btn = discord.ui.Button(
            label=msg.ADM_ART_BTN_RENAME,
            style=discord.ButtonStyle.primary,
            row=2,
        )
        delete_btn = discord.ui.Button(
            label=msg.ADM_ART_BTN_DELETE,
            style=discord.ButtonStyle.danger,
            row=2,
        )

        async def _pick(interaction: discord.Interaction) -> None:
            if not await ack_component(interaction):
                return
            chosen = select.values[0] if select.values else self.art_id
            await _edit_admin_art_list(
                interaction,
                scope=self.scope,
                page=self.page,
                selected_id=chosen,
            )

        async def _prev(interaction: discord.Interaction) -> None:
            if not await ack_component(interaction):
                return
            await _edit_admin_art_list(interaction, scope=self.scope, page=self.page - 1)

        async def _next(interaction: discord.Interaction) -> None:
            if not await ack_component(interaction):
                return
            await _edit_admin_art_list(interaction, scope=self.scope, page=self.page + 1)

        async def _rename(interaction: discord.Interaction) -> None:
            await interaction.response.send_modal(
                _ArtRenameModal(art_id=self.art_id, scope=self.scope, page=self.page)
            )

        async def _delete(interaction: discord.Interaction) -> None:
            if not await ack_component(interaction):
                return
            store = get_store()
            result = arts.delete_art(store, self.art_id, force=False)
            cog = interaction.client.get_cog("FanpointCog")
            if result.mode == "missing":
                await send_ephemeral(
                    interaction,
                    msg.ADM_ART_NOT_FOUND.format(id=self.art_id),
                    persist=True,
                )
                return
            if result.mode == "need_force":
                await send_ephemeral(
                    interaction,
                    msg.ADM_ART_DELETE_NEED_FORCE.format(
                        id=self.art_id,
                        owners=len(result.owner_ids),
                        until=arts.format_save_until_ja(result.save_until_iso),
                    ),
                    persist=True,
                )
                return
            if result.mode == "save_until" and isinstance(cog, FanpointCog):
                fails = await cog._notify_art_save_until([self.art_id], result.save_until_iso)
                text = msg.ADM_ART_DELETE_SAVE.format(
                    id=self.art_id,
                    until=arts.format_save_until_ja(result.save_until_iso),
                    owners=len(result.owner_ids),
                )
                if fails:
                    text += f"\nDM失敗 {fails} 件"
                await cog._refresh_shop_panel_safe()
                await send_ephemeral(interaction, text, persist=True)
                await _edit_admin_art_list(
                    interaction, scope=self.scope, page=self.page, selected_id=self.art_id
                )
                return
            if isinstance(cog, FanpointCog):
                await cog._delete_art_dms(arts.take_dm_records_for_arts([self.art_id]))
                await cog._refresh_shop_panel_safe()
            await send_ephemeral(
                interaction,
                msg.ADM_ART_DELETE_OK.format(id=self.art_id),
                persist=True,
            )
            await _edit_admin_art_list(interaction, scope=self.scope, page=self.page)

        select.callback = _pick  # type: ignore[method-assign]
        prev_btn.callback = _prev  # type: ignore[method-assign]
        next_btn.callback = _next  # type: ignore[method-assign]
        rename_btn.callback = _rename  # type: ignore[method-assign]
        delete_btn.callback = _delete  # type: ignore[method-assign]
        self.add_item(select)
        self.add_item(prev_btn)
        self.add_item(next_btn)
        self.add_item(rename_btn)
        self.add_item(delete_btn)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(FanpointCog(bot))
