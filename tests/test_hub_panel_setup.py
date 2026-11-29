"""`/hub setup` の結果整形。"""

from __future__ import annotations

from hub.panel_setup import SetupResult, format_setup_results


def test_format_setup_results_ok() -> None:
    text = format_setup_results(
        [
            SetupResult("rank", True, "#rank"),
            SetupResult("shop", True, "#shop"),
            SetupResult("recruit", True, "スキップ（機能オフ）"),
        ]
    )
    assert text.startswith("完了:")
    assert "OK rank" in text


def test_format_setup_results_fail() -> None:
    text = format_setup_results(
        [
            SetupResult("shop", True, "#shop"),
            SetupResult("gamerole", False, "権限不足"),
        ]
    )
    assert text.startswith("不足あり:")
    assert "失敗 gamerole" in text
