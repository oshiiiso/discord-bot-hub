"""アンケートプール一括投入のパース／追記。"""

from __future__ import annotations

from pathlib import Path

import pytest

from fanpoint.polls import (
    POLL_IMPORT_MAX_ITEMS,
    PollImportError,
    add_polls,
    parse_poll_file,
)
from fanpoint.storage import FanpointStore


def test_parse_poll_txt_ok_and_comments() -> None:
    raw = """
# コメント
今日のごはんは？,ラーメン,カレー

今日の朝何した？,ランニング,勉強
""".strip()
    items = parse_poll_file("polls.txt", raw)
    assert len(items) == 2
    assert items[0]["question"] == "今日のごはんは？"
    assert items[0]["option_a"] == "ラーメン"
    assert items[1]["option_b"] == "勉強"


def test_parse_poll_txt_quoted_comma() -> None:
    items = parse_poll_file(
        "q.txt",
        '"質問,にカンマ",選択肢A,選択肢B\n',
    )
    assert items[0]["question"] == "質問,にカンマ"


def test_parse_poll_txt_bad_line() -> None:
    with pytest.raises(PollImportError) as ei:
        parse_poll_file("x.txt", "質問だけ\nA,B,C")
    assert ei.value.code == "FP-POLL-IMPORT-01"
    assert "1行目" in ei.value.detail


def test_parse_poll_json_seed_shape() -> None:
    raw = """
{"polls":[
  {"question":"Q1","option_a":"A1","option_b":"B1"},
  {"question":"Q2","option_a":"A2","option_b":"B2"}
]}
""".strip()
    items = parse_poll_file("fanpoint_poll_seed.json", raw.encode("utf-8"))
    assert len(items) == 2
    assert items[1]["question"] == "Q2"


def test_parse_poll_empty_raises() -> None:
    with pytest.raises(PollImportError) as ei:
        parse_poll_file("empty.txt", "# only\n\n")
    assert ei.value.code == "FP-POLL-IMPORT-01"


def test_parse_poll_item_limit() -> None:
    lines = [f"q{i},a{i},b{i}" for i in range(POLL_IMPORT_MAX_ITEMS + 1)]
    with pytest.raises(PollImportError) as ei:
        parse_poll_file("many.txt", "\n".join(lines))
    assert ei.value.code == "FP-POLL-IMPORT-02"


def test_add_polls_appends(tmp_path: Path) -> None:
    store = FanpointStore(tmp_path / "fp.json")
    store.data["poll_pool"] = [
        {"question": "既存", "option_a": "a", "option_b": "b"},
    ]
    store.save()
    items = parse_poll_file("p.txt", "新規,x,y")
    total = add_polls(store, items)
    assert total == 2
    assert store.data["poll_pool"][1]["question"] == "新規"
