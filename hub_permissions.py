"""hub 全体および機能別の管理／上位ロール判定。"""

from __future__ import annotations

import discord

from config import HUB_ADMIN_ROLE_IDS, HUB_ALLOW_DEBUG, HUB_SENIOR_ROLE_IDS
from fanpoint import messages as fp_msg
from replies import send_ephemeral

MSG_NOT_ADMIN = fp_msg.ADM_NOT_ADMIN
MSG_NOT_SENIOR = fp_msg.ADM_NOT_SENIOR
MSG_DEBUG_DISABLED = fp_msg.ADM_DEBUG_DISABLED


def is_hub_admin(member: discord.Member) -> bool:
    """通常管理。manage_guild または HUB_ADMIN_ROLE_IDS（空なら administrator）。"""
    if member.guild_permissions.manage_guild:
        return True
    if not HUB_ADMIN_ROLE_IDS:
        return bool(member.guild_permissions.administrator)
    return bool({r.id for r in member.roles} & HUB_ADMIN_ROLE_IDS)


def is_hub_senior(member: discord.Member) -> bool:
    """削除・破壊的操作。通常管理に加え HUB_SENIOR_ROLE_IDS（未設定なら拒否）。"""
    if not is_hub_admin(member):
        return False
    if not HUB_SENIOR_ROLE_IDS:
        return False
    return bool({r.id for r in member.roles} & HUB_SENIOR_ROLE_IDS)


def is_hub_debug_allowed() -> bool:
    """検証用。HUB_ALLOW_DEBUG=1。"""
    return bool(HUB_ALLOW_DEBUG)


def is_feature_admin(member: discord.Member, feature_role_ids: frozenset[int]) -> bool:
    """hub 通常管理、または当該機能の *_ADMIN_ROLE_IDS。"""
    if is_hub_admin(member):
        return True
    if not feature_role_ids:
        return False
    return bool({r.id for r in member.roles} & feature_role_ids)


async def hub_admin_gate(interaction: discord.Interaction) -> bool:
    if not isinstance(interaction.user, discord.Member) or not is_hub_admin(interaction.user):
        await send_ephemeral(interaction, MSG_NOT_ADMIN)
        return False
    return True


async def feature_admin_gate(
    interaction: discord.Interaction,
    feature_role_ids: frozenset[int],
) -> bool:
    """機能の通常管理。HUB 通常管理または機能別 ADMIN ロール。"""
    if not isinstance(interaction.user, discord.Member) or not is_feature_admin(
        interaction.user, feature_role_ids
    ):
        await send_ephemeral(interaction, MSG_NOT_ADMIN)
        return False
    return True


async def hub_senior_gate(interaction: discord.Interaction) -> bool:
    if not isinstance(interaction.user, discord.Member):
        await send_ephemeral(interaction, MSG_NOT_ADMIN)
        return False
    if not is_hub_admin(interaction.user):
        await send_ephemeral(interaction, MSG_NOT_ADMIN)
        return False
    if not is_hub_senior(interaction.user):
        await send_ephemeral(interaction, MSG_NOT_SENIOR, persist=True)
        return False
    return True


async def hub_debug_gate(interaction: discord.Interaction) -> bool:
    """通常管理 かつ HUB_ALLOW_DEBUG。"""
    if not await hub_admin_gate(interaction):
        return False
    if not is_hub_debug_allowed():
        await send_ephemeral(interaction, MSG_DEBUG_DISABLED, persist=True)
        return False
    return True


async def feature_debug_gate(
    interaction: discord.Interaction,
    feature_role_ids: frozenset[int],
) -> bool:
    """機能の通常管理（HUB または機能別）かつ HUB_ALLOW_DEBUG。"""
    if not await feature_admin_gate(interaction, feature_role_ids):
        return False
    if not is_hub_debug_allowed():
        await send_ephemeral(interaction, MSG_DEBUG_DISABLED, persist=True)
        return False
    return True
