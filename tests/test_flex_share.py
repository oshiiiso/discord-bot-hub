"""自慢共有のクールダウン・文言単体テスト。"""

from __future__ import annotations

from types import SimpleNamespace

from services import flex_share


def test_flex_share_body_format() -> None:
    user = SimpleNamespace(mention="<@123>")
    text = flex_share.format_share_content(user=user, comment="攻略向けに組んだよ")
    assert text == "<@123> が投稿\n【ひとこと】\n攻略向けに組んだよ"


def test_flex_share_cooldown(monkeypatch) -> None:
    import config as cfg

    monkeypatch.setattr(cfg, "BUILDCARD_FLEX_SHARE_CARD_SECONDS", 10)
    monkeypatch.setattr(cfg, "BUILDCARD_FLEX_SHARE_USER_SECONDS", 3)
    # services.flex_share は import 時に定数を読んでいるので再読込相当で差し替え
    monkeypatch.setattr(flex_share, "BUILDCARD_FLEX_SHARE_CARD_SECONDS", 10)
    monkeypatch.setattr(flex_share, "BUILDCARD_FLEX_SHARE_USER_SECONDS", 3)
    flex_share.clear_cooldowns_for_tests()

    wait0 = flex_share.cooldown_wait(user_id=1, card_message_id=100)
    assert not wait0.blocked

    flex_share.arm_cooldown(user_id=1, card_message_id=100)
    wait1 = flex_share.cooldown_wait(user_id=1, card_message_id=100)
    assert wait1.blocked
    assert wait1.card_left > 0 and wait1.user_left > 0

    # 別カードでもユーザー冷却は残る
    wait_other = flex_share.cooldown_wait(user_id=1, card_message_id=101)
    assert wait_other.user_left > 0
    assert wait_other.card_left == 0

    # 別ユーザーは同一カード冷却のみ
    wait_user2 = flex_share.cooldown_wait(user_id=2, card_message_id=100)
    assert wait_user2.card_left > 0
    assert wait_user2.user_left == 0
