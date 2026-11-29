"""Bot 権限の実行前チェック。"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import patch

from bot_perms import (
    BotPermsAudit,
    ChannelAuditLine,
    IntentAuditLine,
    INVITE_GUILD_PERMS,
    READ_SCORE,
    READ_SCORE_PREREACT,
    audit_bot_perms,
    format_bot_perms_audit,
    format_perm_labels,
    missing_channel_perm_labels,
    missing_guild_perm_labels,
)


def test_missing_channel_perm_labels() -> None:
    perms = SimpleNamespace(
        view_channel=True,
        send_messages=False,
        mention_everyone=False,
    )
    me = SimpleNamespace()
    guild = SimpleNamespace(me=me)
    channel = SimpleNamespace(guild=guild, permissions_for=lambda _m: perms)

    missing = missing_channel_perm_labels(
        channel, "view_channel", "send_messages", "mention_everyone"
    )
    assert missing == ["メッセージを送信", "@everyone／@here のメンション"]
    assert "送信" in format_perm_labels(missing)


def test_missing_guild_manage_roles() -> None:
    me = SimpleNamespace(guild_permissions=SimpleNamespace(manage_roles=False))
    guild = SimpleNamespace(me=me)
    assert missing_guild_perm_labels(guild, "manage_roles") == ["ロールの管理"]


def test_bot_member_unresolved() -> None:
    channel = SimpleNamespace(guild=SimpleNamespace(me=None))
    assert missing_channel_perm_labels(channel, "send_messages") == ["Botメンバー未解決"]


def test_invite_guild_perms_covers_core() -> None:
    for name in (
        "send_messages",
        "manage_roles",
        "manage_channels",
        "move_members",
        "mention_everyone",
        "change_nickname",
    ):
        assert name in INVITE_GUILD_PERMS


def test_read_score_prereact_for_info_flex_notify() -> None:
    """先付け kind は Bot にリアクションを追加が必要（一般×でも先付け押下可）。"""
    assert "add_reactions" in READ_SCORE_PREREACT
    assert "add_reactions" not in READ_SCORE
    assert format_perm_labels(["リアクションを追加"]) == "リアクションを追加"


def test_format_bot_perms_audit_ok() -> None:
    text = format_bot_perms_audit(
        BotPermsAudit(
            guild_missing=[],
            intents=[IntentAuditLine("voice_states", "Voice State Intent", True)],
            channels=[
                ChannelAuditLine("交換所", 1, "ok", detail="#shop"),
            ],
        )
    )
    assert text.startswith("完了:")
    assert "ギルド権限: OK" in text
    assert "チャンネル OK: 1 件" in text


def test_format_bot_perms_audit_unset_only() -> None:
    text = format_bot_perms_audit(
        BotPermsAudit(
            guild_missing=[],
            intents=[],
            channels=[],
            skipped_unset=["交換所（`FANPOINT_SHOP_CHANNEL_ID`）"],
        )
    )
    assert "未設定のCHあり" in text
    assert "FANPOINT_SHOP_CHANNEL_ID" in text


def test_skipped_label_includes_env() -> None:
    from bot_perms import _skipped_label

    assert _skipped_label("交換所", "FANPOINT_SHOP_CHANNEL_ID") == (
        "交換所（`FANPOINT_SHOP_CHANNEL_ID`）"
    )


def test_format_bot_perms_audit_missing() -> None:
    text = format_bot_perms_audit(
        BotPermsAudit(
            guild_missing=["ロールの管理"],
            intents=[IntentAuditLine("voice_states", "Voice State Intent", False)],
            channels=[
                ChannelAuditLine("交換所", 1, "ok", detail="#shop"),
                ChannelAuditLine(
                    "アンケート", 2, "missing_perms", detail="@everyone／@here のメンション"
                ),
            ],
            skipped_unset=["未設定A（`SOME_ENV`）"],
        )
    )
    assert text.startswith("不足あり:")
    assert "ロールの管理" in text
    assert "Intent 不足" in text
    assert "不足 アンケート" in text
    # 不足を先に出し、OK は件数のみ
    assert text.index("不足 アンケート") < text.index("チャンネル OK:")


def test_audit_bot_perms_guild_and_intents() -> None:
    guild_perms = SimpleNamespace(
        **{n: (n != "manage_roles") for n in INVITE_GUILD_PERMS}
    )
    guild = SimpleNamespace(
        me=SimpleNamespace(guild_permissions=guild_perms),
        get_channel=lambda _cid: None,
    )
    intents = SimpleNamespace(
        message_content=True,
        reactions=True,
        members=False,
        voice_states=True,
    )
    skipped = ["交換所（`FANPOINT_SHOP_CHANNEL_ID`）"]

    async def _run():
        with patch(
            "bot_perms.collect_channel_audit_targets",
            return_value=([], skipped),
        ):
            return await audit_bot_perms(guild, intents=intents)  # type: ignore[arg-type]

    result = asyncio.run(_run())
    assert result.guild_missing == ["ロールの管理"]
    assert any(i.attr == "members" and not i.ok for i in result.intents)
    assert result.skipped_unset == skipped
    assert result.perms_ok is False
    assert not result.ok


def test_audit_bot_perms_channel_not_found() -> None:
    from bot_perms import ChannelAuditTarget

    guild_perms = SimpleNamespace(**{n: True for n in INVITE_GUILD_PERMS})
    guild = SimpleNamespace(me=SimpleNamespace(guild_permissions=guild_perms))

    async def _run():
        with (
            patch(
                "bot_perms.collect_channel_audit_targets",
                return_value=(
                    [ChannelAuditTarget("アンケート", 99, ("send_messages",))],
                    [],
                ),
            ),
            patch("bot_perms._resolve_guild_channel", return_value=None),
        ):
            return await audit_bot_perms(guild)  # type: ignore[arg-type]

    result = asyncio.run(_run())
    assert result.channels[0].status == "not_found"
    assert not result.ok
