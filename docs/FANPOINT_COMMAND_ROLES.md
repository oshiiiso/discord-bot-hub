# `/fanpoint` コマンド権限棚卸し

ステータス: **確定**  
関連: [FANPOINT_SPEC.md](./FANPOINT_SPEC.md) §6、[FANPOINT_PURGE_SPEC.md](./FANPOINT_PURGE_SPEC.md)

運営でも「消す・個人の点／IDを見る」操作は通常の管理ロールだけでは足りない。  
削除・個人情報など限定操作は **管理として通ったうえ**、さらに `HUB_SENIOR_ROLE_IDS`（上位ロール）が必要。  
拒否時の文言: `ロール権限が足りないから、この操作はできないよ`（`ADM_NOT_SENIOR`）。

---

## 1. 権限の段

| 段 | env / 条件 | 意味 |
|---|---|---|
| 通常管理 | hub 通常管理 **または** `FANPOINT_ADMIN_ROLE_IDS` | 設置・追加・一覧など日常運営 |
| 上位（限定） | **hub 通常管理** **かつ** `HUB_SENIOR_ROLE_IDS` | 削除・一括掃除・個人の点／送信者ID。機能別 ADMIN だけでは不可 |
| debug | 通常管理（上） **かつ** `HUB_ALLOW_DEBUG=1` | 検証用。本番オフ。上位ロールは不要 |

### 上位ゲートの要点

- **`manage_guild` だけでは限定コマンドは不可**（サーバ管理権限のすり抜け防止）
- **`HUB_SENIOR_ROLE_IDS` 未設定時は限定コマンドをすべて拒否**（締め忘れで開かない）
- Discord 連携のコマンド権限でも非表示にしてよい（推奨）。実行時ゲートが正
- 下位には「ロール権限が足りない」と返す（env 名やロール ID は出さない）

### 質問箱・絵審査 UI

スラッシュ以外の **回答／採用／却下ボタン** は  
hub 通常管理／`FANPOINT_ADMIN_ROLE_IDS`／`FANPOINT_QUESTION_ANSWER_ROLE_IDS`／`manage_guild`。  
上位ロールは不要（公開回答・審査の日常作業）。  
ファンレター／コラボのおしーそDM上では、届け先ユーザー（`FANPOINT_QUESTION_DM_USER_ID`）も回答／却下可。

---

## 2. 分類一覧（`/fanpoint`）

### 2.1 通常管理

| コマンド | 備考 |
|---|---|
| `ping` | 疎通 |
| `rank setup` / `refresh` / `history-post` | パネル・履歴 |
| `shop setup` / `list` / `show` | カタログ閲覧・設置 |
| `shop add-color` / `add-shoulder` / `edit-color` / `edit-shoulder` | 商品追加・編集 |
| `question setup` | パネル設置 |
| `poll add` / `import` / `list` / `post` / `close` | アンケート運営 |
| `seal add` / `edit` / `gift` | 追加・編集・付与（所持を増やす） |
| `pet scan` / `add` / `list` / `show` / `promote` / `retire` / `stats` | 追加・閲覧・投入・排出（delete/take 以外） |
| `art scan` / `add` / `list` / `show` / `edit` / `promote` / `retire` / `stats` | 同上 |

### 2.2 上位・削除

| コマンド | 備考 |
|---|---|
| `reset` / `reset-user` | ユーザー状態の消去 |
| `purge` | スコープ一括掃除（[PURGE_SPEC](./FANPOINT_PURGE_SPEC.md)） |
| `shop remove` | カタログ行削除（シールは画像・全所持も） |
| `seal remove` | カタログ・画像・全所持 |
| `pet delete` / `art delete` | プール画像削除 |
| `pet take` / `art take` / `seal take` | 個人の所持回収 |

### 2.3 上位・個人情報

| コマンド | 備考 |
|---|---|
| `show` | 指定ユーザーの点・所持の詳細 |
| `add` / `remove` | 手動加減算（個人の点を直接触る） |
| `question list` / `question show` | 送信者名・メンバーIDを含む |

### 2.4 debug（上位ロール不要・本番オフ）

| コマンド | 備考 |
|---|---|
| `debug simulate-month-end` | `dry_run` 既定 true |
| `debug color-migrate` | |
| `debug grant-all` / `grant-balance` | |
| `debug clear-*` | omikuji / daily / gacha / question 系 |
| `debug explain` | 内訳・加点判定 |
| `debug seed-rank` / `clear-seed` | |

---

## 3. 他 cog

正は [HUB_COMMAND_ROLES.md](./HUB_COMMAND_ROLES.md)。`hub_permissions` で通常／上位を fanpoint と同型に揃えた。

| 機能 | 通常管理 | 上位 |
|---|---|---|
| `/fancode` | `check`（＋ `FANCODE_ADMIN` 可）。debug | `clear` |
| `/buildcard` | setup 等（＋ `BUILDCARD_ADMIN` 可）。debug | （なし） |
| `/recruit` | `panel`（＋ `RECRUIT_ADMIN` 可） | （なし） |
| `/gamerole` | setup / sync / status（＋ `GAMEROLE_ADMIN`／`manage_roles`）。strip の dry_run | `strip-game-roles` 本番 |

---

## 4. 運用セットアップ

1. 通常運営用ロールを `HUB_ADMIN_ROLE_IDS` に入れる  
2. 機能別スタッフがいれば各 `*_ADMIN_ROLE_IDS`（例: `FANPOINT_ADMIN_ROLE_IDS`）。空のままでも可  
3. 削除・個人情報を触ってよい上位ロールだけを `HUB_SENIOR_ROLE_IDS` に入れる  
4. 本番で `HUB_ALLOW_DEBUG=0`（または未設定）  
5. Discord アプリのコマンド権限でも管理コマンドの可視を絞る（推奨。機能別スタッフを使うならそのロールにも許可）

---

## 5. 改訂履歴

| 日付 | 内容 |
|---|---|
| 2026-12-01 | `poll import` をアンケート運営に追加 |
| 2026-11-27 | §3 を HUB_COMMAND_ROLES へ。clear／strip 本番は上位 |
| 2026-11-27 | env を `HUB_SENIOR_ROLE_IDS` に改名。拒否文言は「ロール権限が足りない…」 |
| 2026-11-27 | 初版。通常／上位（削除・個人情報）／debug。他 cog は参考列挙 |
