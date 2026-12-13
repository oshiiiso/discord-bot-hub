"""囲い隊ポイントの加点・アンケートシードの単体テスト。"""

from __future__ import annotations

from pathlib import Path

from fanpoint import points
from fanpoint.polls import ensure_seed, pop_for_post, vote
from fanpoint.storage import FanpointStore


def test_chat_and_omikuji(tmp_path: Path) -> None:
    store = FanpointStore(tmp_path / "fp.json")
    assert points.try_chat_post(store, 1, 100) == 1
    assert points.try_chat_post(store, 1, 101) == 1
    monthly, wallet = points.balance(store, 1)
    assert monthly == 2 and wallet == 2
    _m, earned, _w = points.balances(store, 1)
    assert earned == 2

    status, pts, rank, text = points.roll_omikuji(store, 1)
    assert status == "ok"
    assert 1 <= pts <= 1000

    assert rank
    assert text
    status2, pts2, rank2, text2 = points.roll_omikuji(store, 1)
    assert status2 == "done"
    assert pts2 == pts
    assert rank2 == rank
    assert text2 == text


def test_spend_does_not_reduce_earned(tmp_path: Path) -> None:
    store = FanpointStore(tmp_path / "fp.json")
    points.add_points(store, 1, 100, reason="t")
    assert points.spend_total(store, 1, 40) is True
    monthly, earned, wallet = points.balances(store, 1)
    assert monthly == 100 and earned == 100 and wallet == 60
    assert points.spend_total(store, 1, 70) is False
    _m, earned2, wallet2 = points.balances(store, 1)
    assert earned2 == 100 and wallet2 == 60


def test_reaction_once_and_undo(tmp_path: Path) -> None:
    store = FanpointStore(tmp_path / "fp.json")
    points.try_info_post(store, 10, 200)
    recv, send = points.try_reaction(
        store, message_id=200, reactor_id=11, owner_id=10, kind="info"
    )
    assert recv == 1 and send == 2
    recv2, send2 = points.try_reaction(
        store, message_id=200, reactor_id=11, owner_id=10, kind="info"
    )
    assert recv2 == 0 and send2 == 0
    points.undo_reaction(store, 200, 11)
    _, total_owner = points.balance(store, 10)
    _, total_reactor = points.balance(store, 11)
    assert total_owner == 5  # info post only
    assert total_reactor == 0


def test_self_reaction_gives_nothing(tmp_path: Path) -> None:
    store = FanpointStore(tmp_path / "fp.json")
    points.try_info_post(store, 10, 201)
    recv, send = points.try_reaction(
        store, message_id=201, reactor_id=10, owner_id=10, kind="info"
    )
    assert recv == 0 and send == 0
    monthly, total = points.balance(store, 10)
    assert monthly == 5 and total == 5


def test_color_purchase_and_equip(tmp_path: Path) -> None:
    from fanpoint import shop_colors

    store = FanpointStore(tmp_path / "fp.json")
    items = (
        shop_colors.ColorItem(role_id=101, price=50, rental_price=80, label="赤"),
        shop_colors.ColorItem(role_id=102, price=100, rental_price=80, label="青"),
    )
    status, price = shop_colors.purchase_or_equip(store, 1, 101, mode="perm", items=items)
    assert status == "insufficient" and price == 50
    points.add_points(store, 1, 80, reason="t")
    status, price = shop_colors.purchase_or_equip(store, 1, 101, mode="perm", items=items)
    assert status == "ok_purchase" and price == 50
    shop_colors.commit_own_and_equip(store, 1, 101, mode="perm", spent=50)
    _, total = points.balance(store, 1)
    assert total == 30
    user = store.user(1)
    assert 101 in shop_colors.owned_ids(user)
    assert shop_colors.equipped_id(user) == 101
    status2, price2 = shop_colors.purchase_or_equip(store, 1, 101, mode="perm", items=items)
    assert status2 == "ok_equip" and price2 == 0
    status3, price3 = shop_colors.purchase_or_equip(store, 1, 101, mode="rental", items=items)
    assert status3 == "blocked_perm" and price3 == 0

    parsed = shop_colors.parse_color_items("101:50:赤,102:100:青|🟠,bad")
    assert len(parsed) == 2 and parsed[0].label == "赤"
    assert parsed[1].emoji == "🟠"


def test_parse_hex_color() -> None:
    import discord

    from fanpoint import shop_colors

    c = shop_colors.parse_hex_color("#FF9900")
    assert isinstance(c, discord.Colour) and c.value == 0xFF9900
    c2 = shop_colors.parse_hex_color("f90")
    assert isinstance(c2, discord.Colour) and c2.value == 0xFF9900
    assert isinstance(shop_colors.parse_hex_color("zz"), str)


def test_allocate_item_id_and_find_by_role(tmp_path: Path) -> None:
    from fanpoint import shop_catalog

    cat = shop_catalog.reset_catalog_for_tests(tmp_path / "fanpoint_shop.json")
    assert shop_catalog.slugify("おしそ囲い隊") == "item"
    assert shop_catalog.allocate_item_id(cat, "shoulder-item") == "shoulder-item"
    cat.upsert(
        {
            "kind": shop_catalog.KIND_SHOULDER,
            "id": "shoulder-item",
            "role_id": 1,
            "price": 240,
            "rental_price": 80,
            "label": "A",
        }
    )
    assert shop_catalog.allocate_item_id(cat, "shoulder-item") == "shoulder-item-2"
    assert shop_catalog.find_by_role_id(cat, kind=shop_catalog.KIND_SHOULDER, role_id=1)["id"] == (
        "shoulder-item"
    )
    assert shop_catalog.find_by_role_id(cat, kind=shop_catalog.KIND_SHOULDER, role_id=99) is None


def test_catalog_sorts_by_kind_then_label(tmp_path: Path) -> None:
    from fanpoint import shop_catalog

    cat = shop_catalog.reset_catalog_for_tests(tmp_path / "fanpoint_shop.json")
    cat.upsert(
        {
            "kind": shop_catalog.KIND_SHOULDER,
            "id": "s-b",
            "role_id": 2,
            "price": 1,
            "rental_price": 1,
            "label": "ベータ",
        }
    )
    cat.upsert(
        {
            "kind": shop_catalog.KIND_COLOR,
            "id": "c-z",
            "role_id": 3,
            "price": 1,
            "rental_price": 1,
            "label": "緑",
        }
    )
    cat.upsert(
        {
            "kind": shop_catalog.KIND_COLOR,
            "id": "c-a",
            "role_id": 1,
            "price": 1,
            "rental_price": 1,
            "label": "オレンジ",
        }
    )
    cat.upsert(
        {
            "kind": shop_catalog.KIND_SHOULDER,
            "id": "s-a",
            "role_id": 4,
            "price": 1,
            "rental_price": 1,
            "label": "アルファ",
        }
    )
    labels = [(x["kind"], x["label"]) for x in cat.items()]
    assert labels == [
        ("color", "オレンジ"),
        ("color", "緑"),
        ("shoulder", "アルファ"),
        ("shoulder", "ベータ"),
    ]
    assert [x["label"] for x in cat.items_by_kind(shop_catalog.KIND_COLOR)] == ["オレンジ", "緑"]


def test_resolve_perm_rental_prices() -> None:
    from fanpoint.shop_catalog import resolve_perm_rental_prices

    assert resolve_perm_rental_prices(
        price=240, rental_price=80, default_perm=1, default_rental=1
    ) == (240, 80)
    assert resolve_perm_rental_prices(
        price=240, rental_price=None, default_perm=1, default_rental=1
    ) == (240, 80)
    assert resolve_perm_rental_prices(
        price=100, rental_price=None, default_perm=1, default_rental=1
    ) == (100, 34)  # ceil(100/3)
    assert resolve_perm_rental_prices(
        price=None, rental_price=80, default_perm=1, default_rental=1
    ) == (240, 80)
    assert resolve_perm_rental_prices(
        price=None, rental_price=None, default_perm=150, default_rental=50
    ) == (150, 50)


def test_shop_catalog_migrate_and_crud(tmp_path: Path) -> None:
    from fanpoint import shop_catalog
    from fanpoint import shop_colors

    cat = shop_catalog.reset_catalog_for_tests(tmp_path / "fanpoint_shop.json")
    n = shop_catalog.migrate_from_env_strings(
        cat,
        color_raw="101:50:赤|🟠,102:100:青",
    )
    assert n == 2
    assert shop_catalog.migrate_from_env_strings(cat, color_raw="101:50:赤") == 0

    colors = shop_colors.color_items()
    assert len(colors) == 2 and colors[0].label == "赤" and colors[0].emoji == "🟠"
    assert colors[0].rental_price > 0

    cat.upsert(
        {
            "kind": shop_catalog.KIND_SHOULDER,
            "id": "brave",
            "role_id": 201,
            "price": 90,
            "rental_price": 120,
            "label": "勇者",
        }
    )
    assert cat.get("brave")["price"] == 90
    cat.upsert(
        {
            "kind": shop_catalog.KIND_SHOULDER,
            "id": "brave",
            "role_id": 201,
            "price": 95,
            "rental_price": 120,
            "label": "勇者",
        }
    )
    assert cat.get("brave")["price"] == 95
    assert cat.remove("brave") is True
    assert cat.get("brave") is None


def test_color_rental_and_shoulder_expire(tmp_path: Path) -> None:
    from datetime import timedelta

    from fanpoint import shop_colors
    from fanpoint import shop_shoulders
    from fanpoint.timeutil import now

    store = FanpointStore(tmp_path / "fp.json")
    colors = (
        shop_colors.ColorItem(role_id=101, price=50, rental_price=40, label="赤"),
        shop_colors.ColorItem(role_id=102, price=100, rental_price=60, label="青"),
    )
    shoulders = (
        shop_shoulders.ShoulderItem(role_id=201, price=80, rental_price=50, label="勇者"),
        shop_shoulders.ShoulderItem(role_id=202, price=80, rental_price=50, label="癒し系"),
    )
    points.add_points(store, 1, 400, reason="t")

    assert shop_colors.purchase_or_equip(store, 1, 101, mode="perm", items=colors)[0] == "ok_purchase"
    shop_colors.commit_own_and_equip(store, 1, 101, mode="perm", spent=50)
    assert shop_colors.equipped(store.user(1)) == (101, "perm")

    status, price = shop_colors.purchase_or_equip(store, 1, 102, mode="rental", items=colors)
    assert status == "ok_purchase" and price == 60
    shop_colors.commit_own_and_equip(store, 1, 102, mode="rental", spent=60)
    user = store.user(1)
    assert shop_colors.equipped(user) == (102, "rental")
    assert user.get("color_restore_perm") == 101

    # 延長購入 → 残期限の先からさらに加算
    before = shop_colors._parse_expires(shop_colors.rental_expires_map(user)[102])
    assert before is not None
    status_x, price_x = shop_colors.purchase_or_equip(
        store, 1, 102, mode="rental", items=colors, extend=True
    )
    assert status_x == "ok_purchase" and price_x == 60
    shop_colors.commit_own_and_equip(store, 1, 102, mode="rental", spent=60)
    after = shop_colors._parse_expires(shop_colors.rental_expires_map(store.user(1))[102])
    assert after is not None and after > before

    user = store.user(1)
    user["color_rentals"]["102"] = (now() - timedelta(seconds=1)).isoformat()
    store.save()
    assert shop_colors.purge_expired(store, 1) is True
    user = store.user(1)
    assert 102 not in shop_colors.rental_expires_map(user)
    assert shop_colors.equipped(user) == (101, "perm")

    assert shop_shoulders.purchase_or_equip(store, 1, 201, mode="perm", items=shoulders)[0] == "ok_purchase"
    shop_shoulders.commit_own_and_equip(store, 1, 201, mode="perm", spent=80)
    assert shop_shoulders.purchase_or_equip(store, 1, 202, mode="rental", items=shoulders)[0] == "ok_purchase"
    shop_shoulders.commit_own_and_equip(store, 1, 202, mode="rental", spent=50)
    user = store.user(1)
    assert shop_shoulders.equipped(user) == (202, "rental")
    assert user.get("shoulder_restore_perm") == 201
    user["shoulder_rentals"]["202"] = (now() - timedelta(seconds=1)).isoformat()
    store.save()
    assert shop_shoulders.purge_expired(store, 1) is True
    assert shop_shoulders.equipped(store.user(1)) == (201, "perm")

    store.user(1)["titles_owned"] = ["old"]
    store.user(1)["title_equipped"] = "old"
    store.save()
    assert shop_shoulders.discard_title_user_data(store) >= 1
    assert "titles_owned" not in store.user(1)


def test_catalog_purges_legacy_titles(tmp_path: Path) -> None:
    import json

    from fanpoint import shop_catalog

    path = tmp_path / "fanpoint_shop.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "items": [
                    {
                        "kind": "color",
                        "id": "color-1",
                        "role_id": 1,
                        "price": 50,
                        "label": "赤",
                    },
                    {"kind": "title_perm", "id": "test", "price": 80, "label": "test"},
                ],
                "migrated_from_env": True,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    cat = shop_catalog.reset_catalog_for_tests(path)
    assert cat.get("test") is None
    assert cat.get("color-1") is not None


def test_leaderboard_and_archive(tmp_path: Path) -> None:
    from fanpoint import ranking
    from fanpoint.timeutil import month_key

    store = FanpointStore(tmp_path / "fp.json")
    points.add_points(store, 1, 10, reason="t")
    points.add_points(store, 2, 30, reason="t")
    points.add_points(store, 3, 20, reason="t")
    points.add_points(store, 4, 0, reason="t")
    top = ranking.leaderboard(store, mode="monthly")
    assert [uid for uid, _ in top] == [2, 3, 1]
    rank, pts, n = ranking.my_standing(store, 3, mode="monthly")
    assert rank == 2 and pts == 20 and n == 3
    rank_out, _, _ = ranking.my_standing(store, 99, mode="monthly")
    assert rank_out is None

    # 在籍フィルタ（退出相当）
    top_live = ranking.leaderboard(store, mode="monthly", allowed_user_ids={1, 3})
    assert [uid for uid, _ in top_live] == [3, 1]

    assert ranking.escape_md("a*b_c") == "a\\*b\\_c"

    # 月跨ぎアーカイブ
    user = store.user(2)
    user["monthly_month"] = "2020-01"
    user["monthly"] = 30
    ranking.ensure_month_user(store, 2, user)
    assert user["monthly"] == 0
    assert user["monthly_month"] == month_key()
    assert ranking.archive_rows(store, "2020-01")[0] == (2, 30)


def test_poll_seed_and_vote(tmp_path: Path) -> None:
    store = FanpointStore(tmp_path / "fp.json")
    ensure_seed(store)
    assert len(store.data["poll_pool"]) >= 10
    item = pop_for_post(store)
    assert item is not None
    store.data["active_poll"] = {
        "question": item["question"],
        "option_a": item["option_a"],
        "option_b": item["option_b"],
        "points": 5,
        "votes": {},
        "closed": False,
    }
    store.save()
    status, pts = vote(store, 7, "a")
    assert status == "ok" and pts == 5
    status2, pts2 = vote(store, 7, "b")
    assert status2 == "changed" and pts2 == 0


def test_pet_scan_and_gacha(tmp_path: Path, monkeypatch) -> None:
    from fanpoint import config as cfg
    from fanpoint import pets

    pet_dir = tmp_path / "pets"
    pet_dir.mkdir()
    (pet_dir / "alpha.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 32)
    (pet_dir / "beta.jpg").write_bytes(b"JPEG" + b"1" * 32)
    monkeypatch.setattr(cfg, "FANPOINT_PET_DIR", pet_dir)
    monkeypatch.setattr(cfg, "FANPOINT_PET_COST", 5)
    monkeypatch.setattr(cfg, "FANPOINT_PET_GACHA_COOLDOWN_SECONDS", 3)
    monkeypatch.setattr(cfg, "FANPOINT_PET_MAX_BYTES", 10_000_000)
    pets.clear_cooldown_for_tests()

    added = pets.scan_pet_dir()
    assert added == 2
    pool = pets.gacha_entries()
    assert len(pool) == 2
    assert all(p.path.is_file() for p in pool)
    assert (pet_dir / "index.json").is_file()
    # 再スキャンは増えない
    assert pets.scan_pet_dir() == 0

    store = FanpointStore(tmp_path / "fp.json")
    status, entry, price = pets.roll_gacha(store, 1)
    assert status == "insufficient" and price == 5
    points.add_points(store, 1, 20, reason="t")
    pets.clear_cooldown_for_tests()
    status, entry, price = pets.roll_gacha(store, 1)
    assert status == "ok" and entry is not None and price == 5
    assert entry.id in pets.owned_ids(store.user(1))
    _, wallet = points.balance(store, 1)
    assert wallet == 15
    _m, earned, _w = points.balances(store, 1)
    assert earned == 20

    # cooldown
    status_cd, _, _ = pets.roll_gacha(store, 1)
    assert status_cd == "cooldown"
    pets.clear_cooldown_for_tests()
    status2, entry2, _ = pets.roll_gacha(store, 1)
    assert status2 == "ok" and entry2 is not None and entry2.id != entry.id
    pets.clear_cooldown_for_tests()
    status3, _, _ = pets.roll_gacha(store, 1)
    assert status3 == "complete"

    e, row, page, total_n = pets.album_page(store, 1, page=0)
    assert e is not None and row is not None and total_n == 2 and page == 0
    assert e.id == entry2.id  # 新しい入手が先頭
    assert pets.format_obtained_ja(row["obtained_at"]).endswith("取得")
    grid, gpage, gpages, gtotal = pets.album_grid(store, 1, page=0)
    assert gtotal == 2 and gpage == 0 and gpages == 1 and len(grid) == 2
    assert grid[0][0].id == entry2.id and grid[1][0].id == entry.id

    monkeypatch.setattr(cfg, "FANPOINT_PET_ALBUM_PAGE_SIZE", 5)
    files = pets.album_attachments([(e, row)])
    assert len(files) == 1 and files[0].filename.startswith("01_")
    full = pets.album_attachment(e)
    assert full is not None
    assert full.filename.endswith("_polaroid.png") or full.filename == e.path.name


def test_pet_waiting_promote_retire_purge(tmp_path: Path, monkeypatch) -> None:
    from datetime import timedelta

    from fanpoint import config as cfg
    from fanpoint import pets
    from fanpoint.timeutil import now

    pet_dir = tmp_path / "pets_b"
    pet_dir.mkdir()
    monkeypatch.setattr(cfg, "FANPOINT_PET_DIR", pet_dir)
    monkeypatch.setattr(cfg, "FANPOINT_PET_POOL_MAX", 2)
    monkeypatch.setattr(cfg, "FANPOINT_PET_MONTHLY_PROMOTE_MAX", 5)
    monkeypatch.setattr(cfg, "FANPOINT_PET_SAVE_UNTIL_DAYS", 7)
    monkeypatch.setattr(cfg, "FANPOINT_PET_MAX_BYTES", 10_000_000)
    monkeypatch.setattr(cfg, "FANPOINT_PET_COST", 1)
    monkeypatch.setattr(cfg, "FANPOINT_PET_GACHA_COOLDOWN_SECONDS", 0)
    pets.clear_cooldown_for_tests()

    # 初期ガチャ2枚
    (pet_dir / "a.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"a" * 16)
    (pet_dir / "b.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"b" * 16)
    assert pets.scan_pet_dir() == 2
    assert len(pets.gacha_entries()) == 2

    w1 = pets.add_waiting_bytes(b"\x89PNG\r\n\x1a\n" + b"c" * 16, filename="c.png")
    w2 = pets.add_waiting_bytes(b"\x89PNG\r\n\x1a\n" + b"d" * 16, filename="d.png")
    assert len(pets.waiting_entries()) == 2
    assert pets.set_display_name(w1.id, "ねこ") is not None
    assert pets.get_entry(w1.id).label() == "ねこ"

    store = FanpointStore(tmp_path / "fp_b.json")
    points.add_points(store, 9, 10, reason="t")
    # 古いガチャを所持させて overflow 時に save_until へ
    old_pool = pets.gacha_entries()
    old_id = old_pool[0].id
    store.user(9)["pets_owned"] = [{"id": old_id, "obtained_at": now().isoformat()}]
    store.save()

    result = pets.promote_from_waiting(store, count=2)
    assert len(result.promoted_ids) == 2
    assert w1.id in result.promoted_ids and w2.id in result.promoted_ids
    assert len(pets.waiting_entries()) == 0
    assert len(pets.gacha_entries()) == 2  # pool max
    assert old_id in result.retired_ids
    retired = pets.get_entry(old_id)
    assert retired is not None and retired.state == pets.STATE_SAVE_UNTIL
    assert retired.save_until

    # 期限前は残る
    purged = pets.purge_expired(store)
    assert purged.removed_pet_ids == []
    assert old_id in pets.owned_ids(store.user(9))

    # 期限後
    past = now() + timedelta(days=10)
    purged2 = pets.purge_expired(store, ref=past)
    assert old_id in purged2.removed_pet_ids
    assert pets.get_entry(old_id) is None
    assert old_id not in pets.owned_ids(store.user(9))

    st = pets.stats()
    assert st.gacha == 2 and st.waiting == 0 and st.promote_used == 2

    # 月次枠を使い切っても skip_monthly（consume_quota=False）なら待機を投入できる
    pets.add_waiting_bytes(b"\x89PNG\r\n\x1a\n" + b"e" * 16, filename="e.png")
    pets.add_waiting_bytes(b"\x89PNG\r\n\x1a\n" + b"f" * 16, filename="f.png")
    data = pets.load_index()
    data["promote_count"] = int(cfg.FANPOINT_PET_MONTHLY_PROMOTE_MAX)
    pets.save_index(data)
    blocked = pets.promote_from_waiting(store, count=2)
    assert blocked.error == "quota_exhausted"
    skipped = pets.promote_from_waiting(store, count=None, consume_quota=False)
    assert len(skipped.promoted_ids) == 2
    assert skipped.error is None
    assert pets.remaining_promote_quota() == 0

    # 待機削除
    w3 = pets.add_waiting_bytes(b"\x89PNG\r\n\x1a\n" + b"g" * 16, filename="g.png")
    deleted = pets.delete_pet(store, w3.id)
    assert deleted.mode == "deleted"
    assert pets.get_entry(w3.id) is None
