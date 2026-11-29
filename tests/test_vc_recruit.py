"""VC 募集ボード・ゲーム候補。"""

from types import SimpleNamespace
from unittest.mock import patch

from gamerole.config import GameItem
from recruit.config import OTHER_GAME_KEY
from recruit.board import (
    MODE_TEXT,
    MODE_VOICE,
    choices_for_member,
    label_for_game_key,
    mention_content,
    other_choice,
    parse_game_key,
    resolve_board_channel,
    resolve_option_emoji,
    role_game_key,
    role_id_for_game_key,
)


def test_parse_game_key() -> None:
    assert parse_game_key("role:123") == 123
    assert parse_game_key("other") is None
    assert parse_game_key("role:x") is None


def test_label_for_game_key_other() -> None:
    assert label_for_game_key(OTHER_GAME_KEY) == "その他"


def test_mention_content() -> None:
    assert mention_content(role_game_key(10)) == "<@&10>"
    assert role_id_for_game_key(role_game_key(10)) == 10
    with patch("recruit.board.parse_items", return_value=()):
        assert mention_content(OTHER_GAME_KEY) is None
        assert role_id_for_game_key(OTHER_GAME_KEY) == 0
    other_items = (
        GameItem(emoji="🎲", role_id=99, label="その他ゲーム", visibility_ids=()),
    )
    with patch("recruit.board.parse_items", return_value=other_items):
        assert mention_content(OTHER_GAME_KEY) == "<@&99>"
        assert role_id_for_game_key(OTHER_GAME_KEY) == 99


def test_modes_defined() -> None:
    assert MODE_VOICE == "voice"
    assert MODE_TEXT == "text"


def test_choices_for_member_owned_plus_other() -> None:
    items = (
        GameItem(emoji="⚔️", role_id=10, label="原神", visibility_ids=(100,)),
        GameItem(emoji="🚂", role_id=20, label="スタレ", visibility_ids=(200,)),
    )
    member = SimpleNamespace(roles=[SimpleNamespace(id=10), SimpleNamespace(id=99)])
    with patch("recruit.board.parse_items", return_value=items):
        choices = choices_for_member(member)  # type: ignore[arg-type]
    assert [c.label for c in choices] == ["原神", "その他"]
    assert choices[0].key == role_game_key(10)


def test_choices_for_member_no_roles_only_other() -> None:
    items = (GameItem(emoji="⚔️", role_id=10, label="原神", visibility_ids=(100,)),)
    member = SimpleNamespace(roles=[SimpleNamespace(id=1)])
    with patch("recruit.board.parse_items", return_value=items):
        choices = choices_for_member(member)  # type: ignore[arg-type]
    assert [c.label for c in choices] == ["その他"]


def test_other_choice_reuses_other_game_emoji() -> None:
    items = (
        GameItem(emoji="⚔️", role_id=10, label="原神", visibility_ids=(100,)),
        GameItem(
            emoji="<:OtherGame:1574661440152018994>",
            role_id=99,
            label="その他ゲーム",
            visibility_ids=(),
        ),
    )
    with patch("recruit.board.parse_items", return_value=items):
        choice = other_choice()
    assert choice.label == "その他"
    assert choice.emoji == "<:OtherGame:1574661440152018994>"
    with patch("recruit.board.parse_items", return_value=items[:1]):
        assert other_choice().emoji is None


def test_resolve_option_emoji_skips_unknown_custom() -> None:
    guild = SimpleNamespace(get_emoji=lambda _id: None)
    assert (
        resolve_option_emoji("<:Missing:1574661356941213757>", guild) is None  # type: ignore[arg-type]
    )
    assert resolve_option_emoji("🎮", guild) == "🎮"  # type: ignore[arg-type]
    assert resolve_option_emoji("<:Valorant:1574661356941213757>", None) is None


def test_resolve_board_channel() -> None:
    board = SimpleNamespace(id=999)
    guild = SimpleNamespace()
    with (
        patch("recruit.board.RECRUIT_OTHER_CHANNEL_ID", 999),
        patch(
            "recruit.board._text_channel",
            side_effect=lambda _g, channel_id: board if channel_id == 999 else None,
        ),
    ):
        assert resolve_board_channel(guild) is board  # type: ignore[arg-type]
