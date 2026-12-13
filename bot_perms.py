"""Bot のチャンネル／ギルド権限を実行前に確認する。

操作者あり: ensure_* → ephemeral で止める。
自動処理: log_missing_* → warning ログのみ。
初回確認: audit_bot_perms（`/hub check-perms`）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from logging import Logger
from typing import Literal

import discord

from replies import send_ephemeral

Audience = Literal["admin", "user"]

# Discord 権限名 → 日本語
PERM_LABELS: dict[str, str] = {
    "view_channel": "チャンネルを見る",
    "send_messages": "メッセージを送信",
    "embed_links": "埋め込みリンク",
    "attach_files": "ファイルを添付",
    "read_message_history": "メッセージ履歴を読む",
    "add_reactions": "リアクションを追加",
    "mention_everyone": "@everyone／@here のメンション",
    "manage_messages": "メッセージの管理",
    "manage_roles": "ロールの管理",
    "manage_channels": "チャンネルの管理",
    "connect": "接続",
    "move_members": "メンバーを移動",
    "create_instant_invite": "招待を作成",
    "mute_members": "メンバーをミュート",
    "change_nickname": "ニックネームの変更",
}

# よく使うセット
SEND_TEXT = ("view_channel", "send_messages")
SEND_PANEL = ("view_channel", "send_messages", "read_message_history")
SEND_EMBED_PANEL = (
    "view_channel",
    "send_messages",
    "embed_links",
    "read_message_history",
)
SEND_FILE = ("view_channel", "send_messages", "attach_files")
SEND_FILE_EMBED = (
    "view_channel",
    "send_messages",
    "embed_links",
    "attach_files",
)
SEND_POLL = ("view_channel", "send_messages")
SEND_POLL_EVERYONE = ("view_channel", "send_messages", "mention_everyone")
GAMEROLE_PANEL = (
    "view_channel",
    "send_messages",
    "add_reactions",
    "read_message_history",
)
CREATE_VC_IN_CATEGORY = ("view_channel", "manage_channels", "connect")
MOVE_IN_VC = ("view_channel", "connect", "move_members")
INVITE_VC = ("view_channel", "create_instant_invite")
READ_SCORE = ("view_channel", "read_message_history")
# info／flex／notify: 加点読取＋Bot先付け（一般はリアクション×でも先付け分は押下可）
READ_SCORE_PREREACT = ("view_channel", "read_message_history", "add_reactions")
FANPOINT_PREREACT_KINDS = frozenset({"info", "flex", "notify"})
HINT_PREREACT_NEED = "先付けあり・リアクション必要"
HINT_PREREACT_NONE = "先付けなし・リアクション不要"
# FanCode clear（purge）用
SEND_AND_MANAGE = (
    "view_channel",
    "send_messages",
    "embed_links",
    "manage_messages",
)
# FanCode 一覧＋追加時ロールメンション通知
SEND_FANCODE = (
    "view_channel",
    "send_messages",
    "embed_links",
    "manage_messages",
    "mention_everyone",
)
# 余剰判定の対象（送信・埋め込み等はカテゴリ一括付与が多くノイズになるので除外）
SURPLUS_WATCH = (
    "add_reactions",
    "mention_everyone",
    "manage_messages",
    "manage_roles",
    "manage_channels",
    "move_members",
    "create_instant_invite",
    "mute_members",
)

# 招待時にまとめて渡す想定のギルド権限（チャンネル上書きは別途 audit）
INVITE_GUILD_PERMS: tuple[str, ...] = (
    "view_channel",
    "send_messages",
    "embed_links",
    "attach_files",
    "read_message_history",
    "add_reactions",
    "mention_everyone",
    "manage_messages",
    "manage_roles",
    "manage_channels",
    "connect",
    "move_members",
    "create_instant_invite",
    "change_nickname",
)

# Developer Portal でオンにする Intent（実行時の bot.intents と照合）
REQUIRED_INTENTS: tuple[tuple[str, str], ...] = (
    ("message_content", "Message Content Intent"),
    ("reactions", "Server Reactions（既定オン想定）"),
    ("members", "Server Members Intent"),
    ("voice_states", "Voice State Intent"),
)

MSG_BOT_PERM_ADMIN = "失敗 — Bot に「{perms}」が足りない（`{code}`）"
MSG_BOT_MEMBER_ADMIN = "失敗 — ギルド上の Bot メンバーを解決できなかった（`{code}`）"
MSG_BOT_PERM_USER = (
    "うまくいかなかったみたい…Bot の権限が足りないみたい（{perms}）。\n"
    "直らないときは、このコードを管理者に教えてね。\n"
    "エラーコード: `{code}`"
)
MSG_BOT_MEMBER_USER = (
    "うまくいかなかったみたい…Bot の状態を確認できなかったよ。\n"
    "直らないときは、このコードを管理者に教えてね。\n"
    "エラーコード: `{code}`"
)


def format_perm_labels(missing: list[str]) -> str:
    return "、".join(missing)


def missing_channel_perm_labels(
    channel: discord.abc.GuildChannel,
    *perm_names: str,
) -> list[str]:
    """足りないチャンネル権限の日本語ラベル。Bot 未解決時は専用1件。"""
    guild = channel.guild
    me = guild.me if guild is not None else None
    if me is None:
        return ["Botメンバー未解決"]
    perms = channel.permissions_for(me)
    out: list[str] = []
    for name in perm_names:
        if not bool(getattr(perms, name, False)):
            out.append(PERM_LABELS.get(name, name))
    return out


def missing_guild_perm_labels(guild: discord.Guild, *perm_names: str) -> list[str]:
    me = guild.me
    if me is None:
        return ["Botメンバー未解決"]
    perms = me.guild_permissions
    out: list[str] = []
    for name in perm_names:
        if not bool(getattr(perms, name, False)):
            out.append(PERM_LABELS.get(name, name))
    return out


def surplus_channel_perm_labels(
    channel: discord.abc.GuildChannel,
    *required_names: str,
) -> list[str]:
    """用途上不要だが Bot が持っている監視対象権限のラベル。"""
    guild = channel.guild
    me = guild.me if guild is not None else None
    if me is None:
        return []
    perms = channel.permissions_for(me)
    required = set(required_names)
    out: list[str] = []
    for name in SURPLUS_WATCH:
        if name in required:
            continue
        if bool(getattr(perms, name, False)):
            out.append(PERM_LABELS.get(name, name))
    return out


def _ephemeral_text(missing: list[str], *, code: str, audience: Audience) -> str:
    if missing == ["Botメンバー未解決"]:
        if audience == "user":
            return MSG_BOT_MEMBER_USER.format(code=code)
        return MSG_BOT_MEMBER_ADMIN.format(code=code)
    perms = format_perm_labels(missing)
    if audience == "user":
        return MSG_BOT_PERM_USER.format(perms=perms, code=code)
    return MSG_BOT_PERM_ADMIN.format(perms=perms, code=code)


async def ensure_channel_perms(
    interaction: discord.Interaction,
    channel: discord.abc.GuildChannel,
    *perm_names: str,
    code: str,
    audience: Audience = "admin",
) -> bool:
    """足りていれば True。不足なら ephemeral して False。"""
    missing = missing_channel_perm_labels(channel, *perm_names)
    if not missing:
        return True
    await send_ephemeral(
        interaction,
        _ephemeral_text(missing, code=code, audience=audience),
        persist=True,
    )
    return False


async def ensure_guild_perms(
    interaction: discord.Interaction,
    guild: discord.Guild,
    *perm_names: str,
    code: str,
    audience: Audience = "admin",
) -> bool:
    missing = missing_guild_perm_labels(guild, *perm_names)
    if not missing:
        return True
    await send_ephemeral(
        interaction,
        _ephemeral_text(missing, code=code, audience=audience),
        persist=True,
    )
    return False


def log_missing_channel_perms(
    log: Logger,
    channel: discord.abc.GuildChannel,
    *perm_names: str,
    code: str,
    context: str,
) -> bool:
    """足りていれば True。不足なら warning して False。"""
    missing = missing_channel_perm_labels(channel, *perm_names)
    if not missing:
        return True
    ch = getattr(channel, "name", None) or channel.id
    log.warning(
        "%s: Bot権限不足 perms=%s channel=#%s code=%s",
        context,
        format_perm_labels(missing),
        ch,
        code,
    )
    return False


def log_missing_guild_perms(
    log: Logger,
    guild: discord.Guild,
    *perm_names: str,
    code: str,
    context: str,
) -> bool:
    missing = missing_guild_perm_labels(guild, *perm_names)
    if not missing:
        return True
    log.warning(
        "%s: Bot権限不足 perms=%s guild=%s code=%s",
        context,
        format_perm_labels(missing),
        guild.id,
        code,
    )
    return False


@dataclass(frozen=True)
class ChannelAuditTarget:
    """設定済みチャンネル1件の監査対象。"""

    label: str
    channel_id: int
    perm_names: tuple[str, ...]
    hint: str = ""


@dataclass
class ChannelAuditLine:
    label: str
    channel_id: int
    status: Literal["ok", "missing_perms", "not_found", "not_guild"]
    detail: str = ""
    # 不足表示用。例: カテゴリ「雑談」 / #まったり
    place: str = ""
    hint: str = ""
    # 用途上不要だが付いている監視対象権限（日本語ラベル）
    extra: list[str] = field(default_factory=list)


@dataclass
class IntentAuditLine:
    attr: str
    label: str
    ok: bool


@dataclass
class BotPermsAudit:
    guild_missing: list[str] = field(default_factory=list)
    intents: list[IntentAuditLine] = field(default_factory=list)
    channels: list[ChannelAuditLine] = field(default_factory=list)
    skipped_unset: list[str] = field(default_factory=list)

    @property
    def perms_ok(self) -> bool:
        """権限・Intent・設定済みCHが足りている（未設定CHは別扱い）。"""
        if self.guild_missing:
            return False
        if any(not i.ok for i in self.intents):
            return False
        return all(c.status == "ok" for c in self.channels)

    @property
    def ok(self) -> bool:
        """セットアップ完了相当。未設定CHがあると False。"""
        return self.perms_ok and not self.skipped_unset


def _skipped_label(label: str, env_name: str) -> str:
    return f"{label}（`{env_name}`）"


def collect_channel_audit_targets() -> tuple[list[ChannelAuditTarget], list[str]]:
    """有効機能の設定CH一覧。未設定は「表示名（`ENV`）」で skipped に。"""
    from config import (
        BUILDCARD_ENABLED,
        BUILDCARD_FLEX_SHARE_CHANNEL_ID,
        CHANNEL_ID,
        FANCODE_ENABLED,
        FANPOINT_ENABLED,
        GAMEROLE_ENABLED,
        RECRUIT_ENABLED,
    )

    targets: list[ChannelAuditTarget] = []
    skipped: list[str] = []
    seen: set[int] = set()

    def _add(
        label: str,
        channel_id: int | None,
        perms: tuple[str, ...],
        *,
        env_name: str,
        hint: str = "",
    ) -> None:
        if not channel_id:
            skipped.append(_skipped_label(label, env_name))
            return
        if channel_id in seen:
            # 同一CHは権限を合成
            for i, t in enumerate(targets):
                if t.channel_id == channel_id:
                    merged = tuple(dict.fromkeys((*t.perm_names, *perms)))
                    hints = tuple(
                        dict.fromkeys(h for h in (t.hint, hint) if h)
                    )
                    targets[i] = ChannelAuditTarget(
                        label=t.label if label in t.label else f"{t.label}／{label}",
                        channel_id=channel_id,
                        perm_names=merged,
                        hint="／".join(hints),
                    )
                    return
        seen.add(channel_id)
        targets.append(
            ChannelAuditTarget(
                label=label,
                channel_id=channel_id,
                perm_names=perms,
                hint=hint,
            )
        )

    if FANCODE_ENABLED:
        from fancode.config import GAME_CONFIG

        fancode_envs = {
            "genshin": "GENSHIN_CHANNEL_ID",
            "starrail": "STARRAIL_CHANNEL_ID",
            "zzz": "ZZZ_CHANNEL_ID",
            "wuthering": "WUTHERING_CHANNEL_ID",
        }
        for key, conf in GAME_CONFIG.items():
            _add(
                f"FanCode:{conf['name']}",
                int(conf.get("channel_id") or 0),
                SEND_FANCODE,
                env_name=fancode_envs.get(key, f"{key.upper()}_CHANNEL_ID"),
            )

    if BUILDCARD_ENABLED:
        _add(
            "BuildCard投稿",
            CHANNEL_ID,
            SEND_FILE_EMBED,
            env_name="BUILDCARD_CHANNEL_ID",
        )
        # 自慢共有先は任意（空なら生成CHと同カテゴリの flex を実行時解決）
        if BUILDCARD_FLEX_SHARE_CHANNEL_ID:
            _add(
                "BuildCard自慢共有",
                BUILDCARD_FLEX_SHARE_CHANNEL_ID,
                SEND_FILE,
                env_name="BUILDCARD_FLEX_SHARE_CHANNEL_ID",
            )

    if RECRUIT_ENABLED:
        from recruit import config as rc

        _add(
            "募集パネル",
            rc.PANEL_CHANNEL_ID,
            SEND_EMBED_PANEL,
            env_name="VC_PANEL_CHANNEL_ID",
        )
        _add(
            "募集ボード",
            rc.RECRUIT_CHANNEL_ID,
            SEND_EMBED_PANEL,
            env_name="VC_RECRUIT_CHANNEL_ID",
        )
        if rc.RECRUIT_OTHER_CHANNEL_ID != rc.RECRUIT_CHANNEL_ID:
            _add(
                "募集ボード(その他)",
                rc.RECRUIT_OTHER_CHANNEL_ID,
                SEND_EMBED_PANEL,
                env_name="VC_RECRUIT_OTHER_CHANNEL_ID",
            )
        for role_id, ch_id in rc.RECRUIT_CHANNELS.items():
            _add(
                f"募集ボード(role:{role_id})",
                ch_id,
                SEND_EMBED_PANEL,
                env_name="VC_RECRUIT_CHANNELS",
            )
        _add(
            "VC作成カテゴリ",
            rc.CREATE_CATEGORY_ID,
            CREATE_VC_IN_CATEGORY,
            env_name="VC_CREATE_CATEGORY_ID",
        )

    if FANPOINT_ENABLED:
        from fanpoint import config as fc

        poll_perms = (
            SEND_POLL_EVERYONE if fc.FANPOINT_POLL_MENTION_EVERYONE else SEND_POLL
        )
        _add(
            "ランキング",
            fc.FANPOINT_RANK_CHANNEL_ID,
            SEND_PANEL,
            env_name="FANPOINT_RANK_CHANNEL_ID",
        )
        _add(
            "交換所",
            fc.FANPOINT_SHOP_CHANNEL_ID,
            SEND_PANEL,
            env_name="FANPOINT_SHOP_CHANNEL_ID",
        )
        _add(
            "アンケート",
            fc.FANPOINT_POLL_CHANNEL_ID,
            poll_perms,
            env_name="FANPOINT_POLL_CHANNEL_ID",
        )
        _add(
            "質問箱パネル",
            fc.FANPOINT_QUESTION_CHANNEL_ID,
            SEND_PANEL,
            env_name="FANPOINT_QUESTION_CHANNEL_ID",
        )
        _add(
            "質問スタッフ",
            fc.FANPOINT_QUESTION_STAFF_CHANNEL_ID,
            SEND_TEXT,
            env_name="FANPOINT_QUESTION_STAFF_CHANNEL_ID",
        )
        _add(
            "質問公開",
            fc.FANPOINT_QUESTION_PUBLIC_CHANNEL_ID,
            SEND_TEXT,
            env_name="FANPOINT_QUESTION_PUBLIC_CHANNEL_ID",
        )
        _add(
            "絵募集審査",
            fc.FANPOINT_ART_SUBMIT_STAFF_CHANNEL_ID,
            SEND_FILE,
            env_name="FANPOINT_ART_SUBMIT_STAFF_CHANNEL_ID",
        )
        _add(
            "自己紹介カード",
            fc.FANPOINT_CARD_CHANNEL_ID,
            SEND_FILE,
            env_name="FANPOINT_CARD_CHANNEL_ID",
        )
        _add(
            "月次履歴",
            fc.FANPOINT_HISTORY_CHANNEL_ID,
            SEND_EMBED_PANEL,
            env_name="FANPOINT_HISTORY_CHANNEL_ID",
        )
        kind_envs = {
            "chat": "FANPOINT_CHANNELS_CHAT",
            "info": "FANPOINT_CHANNELS_INFO",
            "flex": "FANPOINT_CHANNELS_FLEX",
            "buildcard": "FANPOINT_CHANNELS_BUILDCARD",
            "notify": "FANPOINT_CHANNELS_NOTIFY",
            "gquestion": "FANPOINT_CHANNELS_GQUESTION",
        }
        for ch_id, kind in fc.FANPOINT_CHANNEL_KINDS.items():
            if kind in FANPOINT_PREREACT_KINDS:
                perms = READ_SCORE_PREREACT
                hint = HINT_PREREACT_NEED
            else:
                perms = READ_SCORE
                hint = HINT_PREREACT_NONE
            _add(
                f"加点:{kind}",
                ch_id,
                perms,
                env_name=kind_envs.get(kind, f"FANPOINT_CHANNELS_{kind.upper()}"),
                hint=hint,
            )

    if GAMEROLE_ENABLED:
        from gamerole import config as gc

        _add(
            "やってるゲーム",
            gc.GAMEROLE_CHANNEL_ID,
            GAMEROLE_PANEL,
            env_name="GAMEROLE_CHANNEL_ID",
            hint=HINT_PREREACT_NEED,
        )

    return targets, skipped


async def _resolve_guild_channel(
    guild: discord.Guild,
    channel_id: int,
) -> discord.abc.GuildChannel | discord.abc.PrivateChannel | discord.Thread | None:
    """キャッシュ→fetch。見つからなければ None。"""
    ch = guild.get_channel(channel_id)
    if ch is None:
        try:
            ch = await guild.fetch_channel(channel_id)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            return None
    if isinstance(ch, discord.abc.GuildChannel):
        if ch.guild is not None and ch.guild.id != guild.id:
            return None
    return ch


async def audit_bot_perms(
    guild: discord.Guild,
    *,
    intents: discord.Intents | None = None,
) -> BotPermsAudit:
    """ギルド権限・Intent・設定チャンネルをまとめて判定。"""
    result = BotPermsAudit()
    result.guild_missing = missing_guild_perm_labels(guild, *INVITE_GUILD_PERMS)

    if intents is not None:
        for attr, label in REQUIRED_INTENTS:
            result.intents.append(
                IntentAuditLine(
                    attr=attr,
                    label=label,
                    ok=bool(getattr(intents, attr, False)),
                )
            )

    targets, skipped = collect_channel_audit_targets()
    result.skipped_unset = skipped
    for t in targets:
        ch = await _resolve_guild_channel(guild, t.channel_id)
        if ch is None:
            result.channels.append(
                ChannelAuditLine(
                    label=t.label,
                    channel_id=t.channel_id,
                    status="not_found",
                    detail="チャンネルが見つからない（ID・権限）",
                    hint=t.hint,
                )
            )
            continue
        if not isinstance(ch, discord.abc.GuildChannel):
            result.channels.append(
                ChannelAuditLine(
                    label=t.label,
                    channel_id=t.channel_id,
                    status="not_guild",
                    detail="ギルドチャンネルではない",
                    hint=t.hint,
                )
            )
            continue
        place = _audit_channel_place(ch)
        name = getattr(ch, "name", str(t.channel_id))
        missing = missing_channel_perm_labels(ch, *t.perm_names)
        extra = surplus_channel_perm_labels(ch, *t.perm_names)
        if missing:
            result.channels.append(
                ChannelAuditLine(
                    label=t.label,
                    channel_id=t.channel_id,
                    status="missing_perms",
                    detail=format_perm_labels(missing),
                    place=place,
                    hint=t.hint,
                    extra=extra,
                )
            )
        else:
            result.channels.append(
                ChannelAuditLine(
                    label=t.label,
                    channel_id=t.channel_id,
                    status="ok",
                    detail=f"#{name}",
                    place=place,
                    hint=t.hint,
                    extra=extra,
                )
            )
    return result


def _audit_channel_place(channel: discord.abc.GuildChannel) -> str:
    """カテゴリとチャンネル名を管理者向けに1行で。"""
    name = getattr(channel, "name", None) or str(getattr(channel, "id", "?"))
    if isinstance(channel, discord.CategoryChannel):
        return f"カテゴリ「{name}」"
    cat = getattr(channel, "category", None)
    cat_name = getattr(cat, "name", None) if cat is not None else None
    if cat_name:
        return f"カテゴリ「{cat_name}」 / #{name}"
    return f"カテゴリなし / #{name}"


def _audit_purpose_line(c: ChannelAuditLine) -> str:
    if c.hint:
        return f"・用途: {c.label}（{c.hint}）"
    return f"・用途: {c.label}"


def format_bot_perms_audit(audit: BotPermsAudit, *, max_len: int = 1900) -> str:
    """管理者向け ephemeral 本文。不足を先に出し、OK は件数要約。"""
    lines: list[str] = []
    has_extra = any(c.extra for c in audit.channels)
    if audit.ok and not has_extra:
        lines.append("完了: Bot 権限・設定CHは足りている")
    elif audit.ok and has_extra:
        lines.append("完了: 必須権限は足りている（余剰あり — 最小にするなら外せる）")
    elif audit.perms_ok and audit.skipped_unset:
        lines.append("権限は足りている（未設定のCHあり — `.env` を確認）")
    else:
        lines.append("不足あり: 招待権限かチャンネル上書きを確認してね")

    if audit.guild_missing:
        lines.append("ギルド権限 不足（サーバー設定 → ロール → Botロール）:")
        for label in audit.guild_missing:
            lines.append(f"・{label}")
    else:
        lines.append("ギルド権限: OK")

    if audit.intents:
        bad = [i.label for i in audit.intents if not i.ok]
        if bad:
            lines.append(f"Intent 不足: {'、'.join(bad)}")
        else:
            lines.append("Intent: OK")

    # 先付けの見方（常時・短い）
    if any(c.hint for c in audit.channels):
        lines.append(
            "先付け: info／flex／notify・やってるゲームはリアクション必要。"
            "chat／gquestion／buildcard は不要"
        )

    bad_chs = [c for c in audit.channels if c.status != "ok"]
    extra_chs = [c for c in audit.channels if c.status == "ok" and c.extra]
    ok_n = sum(1 for c in audit.channels if c.status == "ok")
    if bad_chs:
        lines.append("チャンネル（不足・失敗）:")
        for c in bad_chs:
            lines.append(_audit_purpose_line(c))
            if c.place:
                lines.append(f"  場所: {c.place}")
            if c.status == "missing_perms":
                lines.append(f"  不足権限: {c.detail}")
            else:
                lines.append(f"  失敗: {c.detail}")
            if c.extra:
                lines.append(f"  余剰: {format_perm_labels(c.extra)}")
            lines.append(f"  id: {c.channel_id}")
    if extra_chs:
        # 不足より短く（1行／CH。場所・idは省略）
        lines.append(f"余剰（任意）: {len(extra_chs)}件")
        for c in extra_chs:
            purpose = c.label
            if c.hint:
                purpose = f"{c.label}（{c.hint}）"
            lines.append(f"・{purpose} — {format_perm_labels(c.extra)}")
    if ok_n:
        lines.append(f"チャンネル OK: {ok_n} 件")

    if audit.skipped_unset:
        sample = "、".join(audit.skipped_unset[:8])
        more = len(audit.skipped_unset) - 8
        tail = f" 他{more}件" if more > 0 else ""
        lines.append(f"未設定（スキップ）: {sample}{tail}")

    text = "\n".join(lines)
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "…"
