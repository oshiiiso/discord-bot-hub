"""本番切替一回限りジョブ（履歴→reset→ガチャプール全消し→inbox）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Awaitable, Callable

from fanpoint import admin_purge
from fanpoint import admin_reset
from fanpoint import config as cfg
from fanpoint import inbox_import
from fanpoint.storage import FanpointStore
from fanpoint.timeutil import now, tz
from logging_config import get_logger

logger = get_logger(__name__)

_FLAG_DONE = "launch_cutover_done"
_FLAG_AT = "launch_cutover_done_at"


@dataclass
class LaunchCutoverResult:
    ran: bool = False
    reason: str = ""
    history: bool = False
    users_reset: int = 0
    pets_purged: dict[str, Any] = field(default_factory=dict)
    arts_purged: dict[str, Any] = field(default_factory=dict)
    inbox: inbox_import.InboxImportResult | None = None
    role_strip_fails: int = 0


def parse_launch_at(raw: str | None = None) -> datetime | None:
    """FANPOINT_LAUNCH_AT を JST aware datetime に。分まで。無効なら None。"""
    s = (raw if raw is not None else cfg.FANPOINT_LAUNCH_AT) or ""
    s = s.strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M"):
        try:
            dt = datetime.strptime(s, fmt)
            return dt.replace(tzinfo=tz())
        except ValueError:
            continue
    logger.warning("FANPOINT_LAUNCH_AT が解釈できない value=%s code=FP-LAUNCH-02", s)
    return None


def is_cutover_done(store: FanpointStore) -> bool:
    return bool(store.data.get(_FLAG_DONE))


def mark_cutover_done(store: FanpointStore) -> None:
    store.data[_FLAG_DONE] = True
    store.data[_FLAG_AT] = now().isoformat()
    store.save(flush=True)


def is_launch_due(store: FanpointStore, *, at: datetime | None = None) -> bool:
    """実行すべきか（未実行かつ現在時刻が指定分以降）。"""
    if is_cutover_done(store):
        return False
    target = parse_launch_at()
    if target is None:
        return False
    n = at or now()
    # 分精度: 指定時刻の分に入ったら以降いつでも（起動キャッチアップ含む）
    return n >= target


async def run_launch_cutover(
    store: FanpointStore,
    *,
    guild: Any | None = None,
    post_history: Callable[[], Awaitable[None]] | None = None,
    refresh_panels: Callable[[], Awaitable[None]] | None = None,
    force: bool = False,
) -> LaunchCutoverResult:
    """切替本体。force=True でフラグ無視（debug 用）。二重実行防止はフラグ。"""
    result = LaunchCutoverResult()
    if not force and not is_launch_due(store):
        if is_cutover_done(store):
            result.reason = "already_done"
        elif parse_launch_at() is None:
            result.reason = "disabled"
        else:
            result.reason = "not_due"
        return result
    if not force and is_cutover_done(store):
        result.reason = "already_done"
        return result

    # 先にフラグを立てて二重実行を防ぐ（途中失敗時はログで分かる）
    mark_cutover_done(store)
    result.ran = True

    try:
        if post_history is not None:
            await post_history()
            result.history = True
    except Exception:
        logger.exception("切替: 月次履歴投稿に失敗 code=FP-LAUNCH-01")

    try:
        summary = admin_reset.reset_all(store, scope="all")
        result.users_reset = int(summary.get("users") or 0)
        user_ids = list(summary.get("user_ids") or [])
        if guild is not None and user_ids:
            result.role_strip_fails = await admin_reset.apply_role_strip(
                guild,
                user_ids,
                colors=True,
                shoulders=True,
            )
    except Exception:
        logger.exception("切替: ユーザー reset に失敗 code=FP-LAUNCH-01")

    try:
        result.pets_purged = admin_purge.execute(store, "pets")
    except Exception:
        logger.exception("切替: ペットプール削除に失敗 code=FP-LAUNCH-01")

    try:
        result.arts_purged = admin_purge.execute(store, "arts")
    except Exception:
        logger.exception("切替: 作品プール削除に失敗 code=FP-LAUNCH-01")

    try:
        inbox_import.inbox_dir().mkdir(parents=True, exist_ok=True)
        result.inbox = inbox_import.import_inbox(store, dry_run=False)
    except Exception:
        logger.exception("切替: inbox 取込に失敗 code=FP-LAUNCH-01")

    try:
        if refresh_panels is not None:
            await refresh_panels()
    except Exception:
        logger.exception("切替: パネル更新に失敗 code=FP-LAUNCH-01")

    logger.info(
        "本番切替完了 users=%s pets=%s arts=%s inbox_pets=%s inbox_arts=%s inbox_seals=%s code=FP-LAUNCH-01",
        result.users_reset,
        (result.pets_purged or {}).get("deleted_entries"),
        (result.arts_purged or {}).get("deleted_entries"),
        len(result.inbox.pets_ok) if result.inbox else 0,
        len(result.inbox.arts_ok) if result.inbox else 0,
        len(result.inbox.seals_ok) if result.inbox else 0,
    )
    return result
