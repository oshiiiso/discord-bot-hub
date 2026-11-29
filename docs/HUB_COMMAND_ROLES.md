# hub 全体のコマンド権限（fanpoint 同型）

ステータス: **確定（2026-11-27）**  
関連: [FANPOINT_COMMAND_ROLES.md](./FANPOINT_COMMAND_ROLES.md)、[SPEC_DECISIONS.md](./SPEC_DECISIONS.md) §11

通常管理／上位（削除・破壊的）／一般の三段に揃える。  
ロール／debug／TZ は **hub 全体**（`HUB_ADMIN_ROLE_IDS` / `HUB_SENIOR_ROLE_IDS` / `HUB_ALLOW_DEBUG` / `HUB_TZ`）。  
機能別スタッフは各 `*_ADMIN_ROLE_IDS`（任意）。判定ヘルパ: `hub_permissions.py`。

---

## 1. 段

| 段 | 条件 | 意味 |
|---|---|---|
| 一般 | （ゲートなし） | ユーザー向け |
| hub 通常管理 | `manage_guild` **または** `HUB_ADMIN_ROLE_IDS`（空なら `administrator`） | 全機能の日常運営 |
| 機能の通常管理 | hub 通常管理 **または** 当該 `*_ADMIN_ROLE_IDS` | その機能の設置・同期などだけ |
| 上位 | **hub 通常管理** **かつ** `HUB_SENIOR_ROLE_IDS`（未設定なら拒否） | 削除・一括破壊。機能別 ADMIN や `manage_guild` だけでは不可 |

| 機能 | 機能別 ADMIN env | 備考 |
|---|---|---|
| FanCode | `FANCODE_ADMIN_ROLE_IDS` | |
| BuildCard | `BUILDCARD_ADMIN_ROLE_IDS` | |
| recruit | `RECRUIT_ADMIN_ROLE_IDS` | |
| fanpoint | `FANPOINT_ADMIN_ROLE_IDS` | 質問回答ボタンは別途 `FANPOINT_QUESTION_ANSWER_ROLE_IDS` |
| gamerole | `GAMEROLE_ADMIN_ROLE_IDS` | 加えて Discord の `manage_roles` でも通常管理可 |

上位（`clear`／`purge`／`strip` 本番など）は常に `HUB_SENIOR`。機能別 ADMIN だけでは不可。

---

## 2. 分類

### FanCode（`/fancode`）

| 段 | コマンド |
|---|---|
| 一般 | `ping` / `status` / `codes` / `history` |
| 通常管理 | `check` |
| debug | `debug mark-new`（🆕表示の検証） |
| 上位 | `clear`（チャンネル purge＋ローカル掃除） |

### BuildCard（`/buildcard`）

| 段 | コマンド |
|---|---|
| 一般 | `ping` / `formula` / `uid` |
| 通常管理 | `setup` / `reload` / `check` / `preview` / `char add` / `set add` |
| debug | `debug previewall`（`HUB_ALLOW_DEBUG=1`） |
| 上位 | （該当なし） |

### recruit（`/recruit`）

| 段 | コマンド |
|---|---|
| 一般 | `ping`、パネルからの募集作成・参加 |
| 通常管理 | `panel` |
| 上位 | （該当なし。部屋のメンバー操作は作成者／移動権限） |

### gamerole（`/gamerole`）

| 段 | コマンド |
|---|---|
| 一般 | パネルへのリアクション |
| 通常管理 | `setup` / `sync` / `status`（`GAMEROLE_ADMIN`／`manage_roles`／hub 通常管理） |
| 上位 | `strip-game-roles`（本番実行。dry_run は通常管理でも可） |

### hub（`/hub`）

| 段 | コマンド |
|---|---|
| 通常管理 | `check-perms`（招待権限・Intent・設定CHの不足判定。初回セットアップ向け） |
| 通常管理 | `setup`（有効機能のパネル一括設置：rank／shop／question／recruit／gamerole／buildcard） |

### fanpoint

[FANPOINT_COMMAND_ROLES.md](./FANPOINT_COMMAND_ROLES.md) が正。

---

## 3. 必要／不要

棚卸しの結論は [SPEC_DECISIONS.md](./SPEC_DECISIONS.md) §16（ほぼ残す。`previewall` は debug。廃止なし）。権限の正は本文。

---

## 4. 改訂履歴

| 日付 | 内容 |
|---|---|
| 2026-11-28 | `/hub setup` 追加 |
| 2026-11-28 | INVENTORY 文書を削除し DECISIONS §16 へ集約 |
| 2026-11-28 | `/hub check-perms` 追加 |
| 2026-11-28 | BuildCard `debug previewall`。INVENTORY 確定 |
| 2026-11-27 | 初版。分類表＋ `hub_permissions`。clear／strip を上位に |
