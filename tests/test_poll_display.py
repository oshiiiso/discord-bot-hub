"""アンケート公開／集計テキストの表示ルール。"""

from __future__ import annotations

from fanpoint.polls import format_open_choices_text, format_poll_content, format_results_text
from fanpoint.views import PollVoteView


def _active(**kwargs):
    base = {
        "day": "2026-12-05",
        "question": "たけのこの里ときのこの山、どっち派？",
        "option_a": "たけのこの里",
        "option_b": "きのこの山",
        "votes": {"1": "a", "2": "a", "3": "b"},
        "closed": False,
        "points": 5,
        "message_id": 1,
    }
    base.update(kwargs)
    return base


def test_open_choices_has_no_tallies() -> None:
    text = format_open_choices_text(_active())
    assert "たけのこの里" in text and "きのこの山" in text
    assert "%" not in text
    assert "人" not in text
    assert "🇦" not in text


def test_results_text_has_tallies_without_ab_emoji() -> None:
    text = format_results_text(_active())
    assert "%" in text
    assert "人" in text
    assert "🇦" not in text and "🇧" not in text
    assert "たけのこの里" in text


def _view_text(view: PollVoteView) -> str:
    bodies: list[str] = []
    for child in view.children:
        content = getattr(child, "content", None)
        if isinstance(content, str):
            bodies.append(content)
    return "\n".join(bodies)


def test_poll_vote_view_open_hides_results() -> None:
    joined = _view_text(PollVoteView(_active(closed=False)))
    assert "たけのこの里" in joined
    # 集計行（**N%** · M人）は出さない。案内文の「人数・％」は可
    assert "**" not in joined or "66%" not in joined
    assert "18人" not in joined
    assert "█" not in joined
    assert "自分だけ見える" in joined


def test_poll_vote_view_closed_shows_results() -> None:
    joined = _view_text(PollVoteView(_active(closed=True)))
    assert "%" in joined
    assert "人" in joined
    assert "█" in joined
    assert "🇦" not in joined


def test_format_poll_content_open_vs_closed() -> None:
    open_txt = format_poll_content(_active(closed=False))
    closed_txt = format_poll_content(_active(closed=True))
    assert "%" not in open_txt
    assert "%" in closed_txt
