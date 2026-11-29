"""VC マネージャの部屋名と保存。"""

from pathlib import Path

from recruit.create_view import (
    apply_occupied_count,
    format_auto_end_when,
    format_capacity,
    format_duration_ja,
    format_member_mentions,
    panel_embed,
    recruit_embed,
    recruit_embed_for_room,
)
from recruit.edit_view import (
    VcEditButton,
    VcEndButton,
    VcPauseButton,
    VcResumeButton,
    recruit_room_view,
)
from recruit.join_view import VcTextJoinButton
from recruit.manage_view import (
    PAGE_SIZE,
    VcManageButton,
    clamp_page,
    page_count,
    slice_page,
)
from recruit.messages import (
    MSG_EMBED_AUTO_END,
    MSG_EMBED_COLOR_CLOSED,
    MSG_EMBED_COLOR_OPEN,
    MSG_EMBED_KIND,
    MSG_EMBED_MEMBERS,
    MSG_EMBED_ROOM,
    MSG_EMBED_STATUS,
    MSG_EMBED_STATUS_CLOSED,
    MSG_EMBED_STATUS_ENDED,
    MSG_EMBED_STATUS_OPEN,
    MSG_OCCUPANCY_UNLIMITED,
    MSG_PANEL_FIELD_EXAMPLE,
    MSG_PANEL_FIELD_HOW,
    MSG_PANEL_FIELD_NOTE,
    MSG_PANEL_TITLE,
)
from recruit.rooms import (
    Room,
    clip_plain,
    composed_room_name,
    count_human_members,
    load_rooms,
    parse_occupancy,
    sanitize_channel_name,
    save_rooms,
    unique_channel_name,
    vacant_remaining_seconds,
)


def test_sanitize_channel_name_uses_custom() -> None:
    assert sanitize_channel_name("Among Us 初心者") == "Among Us 初心者"


def test_composed_room_name_joins_parts() -> None:
    assert composed_room_name("原神", "聖遺物厳選") == "原神-聖遺物厳選"


def test_composed_room_name_skips_empty_title() -> None:
    assert composed_room_name("原神", "") == "原神"


def test_composed_room_name_game_only() -> None:
    assert composed_room_name("Among Us", "") == "Among Us"


def test_composed_room_name_truncates_to_100() -> None:
    name = composed_room_name("原神", "あ" * 120)
    assert name.startswith("原神-")
    assert len(name) <= 100


def test_unique_channel_name_increments() -> None:
    assert unique_channel_name("原神", set()) == "原神"
    assert unique_channel_name("原神", {"原神"}) == "原神-1"
    assert unique_channel_name("原神", {"原神", "原神-1"}) == "原神-2"


def test_clip_plain_keeps_newlines_and_drops_controls() -> None:
    assert clip_plain("  a\x00b  ", 10) == "ab"
    assert clip_plain("a\n\n\nb", 10, keep_newlines=True) == "a\n\nb"


def test_parse_occupancy_default_and_range() -> None:
    assert parse_occupancy("") is None
    assert parse_occupancy(" 8 ") == 8
    assert parse_occupancy("1") == 1
    assert parse_occupancy("15") == 15
    assert parse_occupancy("99") == 99
    assert parse_occupancy("１５") == 15
    assert parse_occupancy("８") == 8
    assert parse_occupancy("0") is None
    assert parse_occupancy("100") is None
    assert parse_occupancy("abc") is None
    assert parse_occupancy("１５人") is None
    assert parse_occupancy("1.5") is None


def test_save_and_load_rooms(tmp_path: Path) -> None:
    path = tmp_path / "vc_rooms.json"
    room = Room(
        voice_channel_id=1,
        guild_id=2,
        message_id=3,
        recruit_channel_id=4,
        invite_url="https://discord.gg/test",
        owner_id=5,
        kind_label="原神",
        title="探索",
        details="夜まで",
        occupancy=8,
    )
    save_rooms({1: room}, path=path)
    loaded = load_rooms(path)
    assert loaded[1] == room
    assert loaded[1].can_edit is True
    assert loaded[1].occupancy == 8


def test_text_only_room_storage_key(tmp_path: Path) -> None:
    path = tmp_path / "vc_rooms.json"
    room = Room(
        voice_channel_id=0,
        guild_id=2,
        message_id=99,
        recruit_channel_id=4,
        invite_url="",
        owner_id=5,
        kind_label="原神",
        title="凸募集",
        text_only=True,
        role_id=10,
    )
    assert room.storage_key == 99
    assert room.participants == [5]
    save_rooms({room.storage_key: room}, path=path)
    loaded = load_rooms(path)
    assert loaded[99].text_only is True
    assert loaded[99].role_id == 10
    assert loaded[99].participants == [5]


def test_text_room_participants_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "vc_rooms.json"
    room = Room(
        voice_channel_id=0,
        guild_id=1,
        message_id=50,
        recruit_channel_id=4,
        invite_url="",
        owner_id=7,
        kind_label="原神",
        title="凸",
        occupancy=4,
        text_only=True,
        participant_ids=[7, 8, 9],
    )
    save_rooms({room.storage_key: room}, path=path)
    loaded = load_rooms(path)[50]
    assert loaded.participants == [7, 8, 9]
    embed = recruit_embed_for_room(loaded, channel_name="原神-凸", occupied=0, room_mention="")
    assert embed is not None
    assert "1/4" not in (embed.description or "")
    assert "3/4" in (embed.description or "")
    assert MSG_EMBED_MEMBERS in (embed.description or "")
    assert "<@7>" in (embed.description or "")
    assert "<@9>" in (embed.description or "")


def test_load_rooms_occupied_once_defaults_false(tmp_path: Path) -> None:
    path = tmp_path / "vc_rooms.json"
    path.write_text(
        '[{"voice_channel_id": 1, "guild_id": 2, "message_id": 3,'
        ' "recruit_channel_id": 4, "invite_url": "https://discord.gg/test",'
        ' "owner_id": 5}]',
        encoding="utf-8",
    )
    loaded = load_rooms(path)
    assert loaded[1].occupied_once is False
    assert loaded[1].created_at == 0.0
    assert loaded[1].card_message_id == 0
    assert loaded[1].can_edit is False
    assert loaded[1].kind_label == ""
    assert loaded[1].occupancy == 0


def test_recruit_embed_for_room_and_edit_button() -> None:
    room = Room(
        voice_channel_id=2,
        guild_id=1,
        message_id=3,
        recruit_channel_id=4,
        invite_url="",
        owner_id=9,
        kind_label="原神",
        title="探索",
        details="初心者歓迎",
        occupancy=0,
        recruiting=True,
    )
    embed = recruit_embed_for_room(
        room,
        channel_name="原神-探索",
        occupied=2,
        room_mention="<#2>",
    )
    assert embed is not None
    description = embed.description or ""
    assert embed.title == "原神-探索"
    assert embed.color is not None and embed.color.value == MSG_EMBED_COLOR_OPEN
    assert "<@9>" in description
    assert "初心者歓迎" in description
    assert f"**{MSG_EMBED_STATUS}**\n{MSG_EMBED_STATUS_OPEN}" in description
    assert f"**👥 人数**\n2/{MSG_OCCUPANCY_UNLIMITED}" in description
    assert f"**{MSG_EMBED_ROOM}**\n<#2>" in description

    room.recruiting = False
    closed = recruit_embed_for_room(
        room,
        channel_name="原神-探索",
        occupied=2,
        room_mention="<#2>",
    )
    assert closed is not None
    closed_desc = closed.description or ""
    assert closed.color is not None and closed.color.value == MSG_EMBED_COLOR_CLOSED
    assert f"**{MSG_EMBED_STATUS}**\n{MSG_EMBED_STATUS_CLOSED}" in closed_desc
    assert MSG_EMBED_ROOM not in closed_desc
    assert "<#2>" not in closed_desc

    legacy = Room(
        voice_channel_id=2,
        guild_id=1,
        message_id=3,
        recruit_channel_id=4,
        invite_url="",
        owner_id=9,
    )
    assert recruit_embed_for_room(
        legacy,
        channel_name="旧部屋",
        occupied=1,
        room_mention="<#2>",
    ) is None

    open_view = recruit_room_view(2, recruiting=True)
    assert any(isinstance(item, VcEditButton) and item.channel_id == 2 for item in open_view.children)
    assert any(isinstance(item, VcManageButton) and item.channel_id == 2 for item in open_view.children)
    assert any(isinstance(item, VcPauseButton) and item.channel_id == 2 for item in open_view.children)
    assert not any(isinstance(item, VcResumeButton) for item in open_view.children)

    closed_view = recruit_room_view(2, recruiting=False)
    assert any(isinstance(item, VcManageButton) and item.channel_id == 2 for item in closed_view.children)
    assert any(isinstance(item, VcResumeButton) and item.channel_id == 2 for item in closed_view.children)
    assert not any(isinstance(item, VcPauseButton) for item in closed_view.children)


def test_manage_page_helpers() -> None:
    assert page_count(0) == 1
    assert page_count(25) == 1
    assert page_count(26) == 2
    assert page_count(50) == 2
    assert page_count(51) == 3
    assert clamp_page(-1, 60) == 0
    assert clamp_page(99, 60) == 2
    items = list(range(30))
    assert slice_page(items, 0) == list(range(PAGE_SIZE))
    assert slice_page(items, 1) == list(range(25, 30))
    assert slice_page(items, 9) == list(range(25, 30))


def test_can_manage_members_owner_or_mover() -> None:
    from types import SimpleNamespace

    from recruit.manage_view import can_manage_members

    room = Room(
        voice_channel_id=2,
        guild_id=1,
        message_id=3,
        recruit_channel_id=4,
        invite_url="",
        owner_id=10,
        kind_label="原神",
    )

    class _Channel:
        def permissions_for(self, member: object) -> object:
            return getattr(member, "perms")

    channel = _Channel()
    owner = SimpleNamespace(id=10, perms=SimpleNamespace(administrator=False, move_members=False))
    mover = SimpleNamespace(id=11, perms=SimpleNamespace(administrator=False, move_members=True))
    admin = SimpleNamespace(id=12, perms=SimpleNamespace(administrator=True, move_members=False))
    other = SimpleNamespace(id=13, perms=SimpleNamespace(administrator=False, move_members=False))
    assert can_manage_members(owner, room, channel)  # type: ignore[arg-type]
    assert can_manage_members(mover, room, channel)  # type: ignore[arg-type]
    assert can_manage_members(admin, room, channel)  # type: ignore[arg-type]
    assert not can_manage_members(other, room, channel)  # type: ignore[arg-type]


def test_format_duration_ja() -> None:
    assert format_duration_ja(0) == "すぐ"
    assert format_duration_ja(10) == "10秒"
    assert format_duration_ja(30) == "30秒"
    assert format_duration_ja(300) == "5分"
    assert format_duration_ja(21600) == "6時間"


def test_format_auto_end_when() -> None:
    # 2026-11-24 16:30 JST
    assert format_auto_end_when(1795505400.0) == "11/24 16:30"


def test_recruit_embed_ended_and_text_end_button() -> None:
    ended = recruit_embed(
        name="原神-凸",
        mention="<@1>",
        details="",
        kind_label="原神",
        occupied=0,
        occupancy=0,
        room_mention="",
        ended=True,
        auto_end_label="11/24 16:30 ごろ（手動でも終了できるよ）",
        member_ids=[1],
    )
    assert MSG_EMBED_STATUS_ENDED in (ended.description or "")
    assert MSG_EMBED_ROOM not in (ended.description or "")
    assert MSG_EMBED_AUTO_END not in (ended.description or "")

    text_view = recruit_room_view(99, recruiting=True, text_only=True)
    join_btn = next(item for item in text_view.children if isinstance(item, VcTextJoinButton))
    assert join_btn.message_id == 99
    assert "取り消す" in join_btn.item.label
    assert any(isinstance(item, VcEndButton) and item.channel_id == 99 for item in text_view.children)
    assert not any(isinstance(item, VcPauseButton) for item in text_view.children)
    assert not any(isinstance(item, VcManageButton) for item in text_view.children)
    assert format_member_mentions([1, 2]) == "<@1> <@2>"

    done_view = recruit_room_view(99, closed=True)
    assert done_view.children == []


def test_panel_embed_explains_flow() -> None:
    embed = panel_embed()
    assert embed.title == MSG_PANEL_TITLE
    description = embed.description or ""
    assert f"**{MSG_PANEL_FIELD_HOW}**" in description
    assert f"**{MSG_PANEL_FIELD_NOTE}**" in description
    assert f"**{MSG_PANEL_FIELD_EXAMPLE}**" in description
    assert "5分" in description
    assert "10秒" in description
    assert "原神-探索" in description
    assert "ゲームを選ぶ" in description
    assert "VCを作る" in description
    assert "募集だけ出す" in description
    assert "編集" in description
    assert "メンバー操作" in description
    assert embed.fields == []


def test_format_capacity_unlimited() -> None:
    assert format_capacity(0, 0) == f"0/{MSG_OCCUPANCY_UNLIMITED}"
    assert format_capacity(3, 0) == f"3/{MSG_OCCUPANCY_UNLIMITED}"
    assert format_capacity(3, 15) == "3/15"


def test_recruit_embed_includes_details_and_join() -> None:
    with_details = recruit_embed(
        name="原神-聖遺物厳選",
        mention="<@1>",
        details="世界ランク60 / 夜まで",
        kind_label="原神",
        occupied=1,
        occupancy=15,
        room_mention="<#2>",
        recruiting=True,
    )
    description = with_details.description or ""
    assert "<@1> が部屋を作りました" in description
    assert "世界ランク60 / 夜まで" in description
    assert f"**{MSG_EMBED_STATUS}**\n{MSG_EMBED_STATUS_OPEN}" in description
    assert f"**{MSG_EMBED_KIND}**\n原神" in description
    assert "**👥 人数**\n1/15" in description
    assert f"**{MSG_EMBED_ROOM}**\n<#2>" in description
    assert description.index("世界ランク60 / 夜まで") < description.index(MSG_EMBED_KIND)
    assert with_details.fields == []

    without = recruit_embed(
        name="原神-聖遺物厳選",
        mention="<@1>",
        details="",
        kind_label="原神",
        occupied=0,
        occupancy=0,
        room_mention="<#2>",
        recruiting=False,
    )
    closed = without.description or ""
    assert f"**👥 人数**\n0/{MSG_OCCUPANCY_UNLIMITED}" in closed
    assert f"**{MSG_EMBED_STATUS}**\n{MSG_EMBED_STATUS_CLOSED}" in closed
    assert MSG_EMBED_ROOM not in closed


def test_apply_occupied_count_updates_description() -> None:
    embed = recruit_embed(
        name="原神-聖遺物厳選",
        mention="<@1>",
        details="",
        kind_label="原神",
        occupied=0,
        occupancy=15,
        room_mention="<#2>",
    )
    assert apply_occupied_count(embed, 3) is True
    assert "**👥 人数**\n3/15" in (embed.description or "")
    assert apply_occupied_count(embed, 3) is False

    unlimited = recruit_embed(
        name="雑談",
        mention="<@1>",
        details="",
        kind_label="雑談",
        occupied=0,
        occupancy=0,
        room_mention="<#2>",
    )
    assert apply_occupied_count(unlimited, 2) is True
    assert f"**👥 人数**\n2/{MSG_OCCUPANCY_UNLIMITED}" in (unlimited.description or "")


def test_apply_occupied_count_updates_legacy_field() -> None:
    embed = recruit_embed(
        name="原神-聖遺物厳選",
        mention="<@1>",
        details="",
        kind_label="原神",
        occupied=1,
        occupancy=8,
        room_mention="<#2>",
    )
    embed.description = "<@1> が部屋を作りました"
    embed.clear_fields()
    embed.add_field(name="人数", value="1/8", inline=True)
    embed.add_field(name="参加する", value="https://discord.gg/test", inline=False)
    assert apply_occupied_count(embed, 4) is True
    assert embed.fields[0].value == "4/8"


def test_vacant_remaining_seconds() -> None:
    assert vacant_remaining_seconds(0, now=1000.0, timeout=300) == 300
    assert vacant_remaining_seconds(900.0, now=1000.0, timeout=300) == 200
    assert vacant_remaining_seconds(600.0, now=1000.0, timeout=300) == -100


def test_count_human_members_ignores_bots() -> None:
    class _M:
        def __init__(self, bot: bool) -> None:
            self.bot = bot

    assert count_human_members([]) == 0
    assert count_human_members([_M(True), _M(True)]) == 0
    assert count_human_members([_M(False), _M(True), _M(False)]) == 2
