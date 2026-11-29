# 交換コード通知（FanCode）仕様書

ステータス: **確定（実装済・文書化）**  
コマンドグループ: `/fancode`  
表示名: ゲーム別交換コードの取得・チャンネル投稿  

関連: [ENV.md](./ENV.md) §2、[SPEC_DECISIONS.md](./SPEC_DECISIONS.md) §11・§14、[SPEC_BACKLOG.md](./SPEC_BACKLOG.md)  
**メンバー／運用のコマンド手順の正本:** [USER.md](./USER.md) の「交換コード」節

---

## 1. 目的

各ゲームの公開交換コードを定期取得し、指定 Discord チャンネルへ通知する。メンバーは通知CHと `/fancode` の参照コマンドで現状を確認できる。

---

## 2. 用語

| 用語 | 意味 |
|---|---|
| ゲームキー | `genshin` / `starrail` / `zzz` / `wuthering` 等（実装の `GAME_CONFIG`） |
| 有効コード | 現在有効として保持しているコード一覧 |
| 履歴 | 追加／削除のログ（参照用） |

---

## 3. 機能本体

1. 起動後、設定間隔（既定1時間）で全ゲームを巡回チェック
2. 各ゲームCHに **一覧 Embed** を1本維持（毎回最終確認時刻を更新）
3. 失効・削除時は履歴に残す
4. **新規表示（🆕）** … 下記

権限の正: [HUB_COMMAND_ROLES.md](./HUB_COMMAND_ROLES.md)。`check` は通常管理、`clear` は上位（`HUB_SENIOR_ROLE_IDS`）。

### 3.1 新規コードの一覧表示

| 項目 | 内容 |
|---|---|
| トリガー | Bot が初めて（または再登場で）検知したとき。`first_seen` を保存 |
| 表示 | 先頭の `🔸` を `🆕` に差し替え。「入力する｜期限」の次行に `{yyyy/M/d} 追加`（ゼロなし・JST） |
| 期間 | 検知日のカレンダー＋`FANCODE_NEW_BADGE_DAYS`（既定3）日後の **23:59:59 JST** まで |
| 再登場 | 一度一覧から消え、再び来たコードは `first_seen` を付け直す |
| 初回導入 | 既存コード一式を初めて保存するときは 🆕 を付けない（スパム防止） |
| 廃止 | 別メッセージの「🎉 新しい交換コードが追加されました」投稿はしない |

---

## 4. コマンド

| コマンド | 誰向け | 内容 |
|---|---|---|
| `/fancode ping` | 一般可 | レイテンシ |
| `/fancode status` | 一般可 | ゲームごとの件数・最終確認・次回目安 |
| `/fancode codes` | 一般可 | 指定ゲームの有効コード一覧（ephemeral） |
| `/fancode history` | 一般可 | 指定ゲームの直近履歴（件数上限あり） |
| `/fancode check` | 通常管理 | 手動ですべてチェック |
| `/fancode clear` | 上位 | 指定／全ゲームCHのメッセージ掃除＋ローカル側掃除 |
| `/fancode debug mark-new` | debug | 保存済みコードに `first_seen` を付けて一覧の 🆕 を試す（`HUB_ALLOW_DEBUG=1`） |
| `/fancode debug clear-new` | debug | `first_seen` を外して 🆕 を消す |

管理応答は ephemeral。Choice は英字＋日本語併記済み。コマンド説明は管理者向けに短く事実ベース。

---

## 5. 設定（環境変数）

| 変数 | 意味 |
|---|---|
| `FANCODE_ENABLED` | 機能オン（未設定＝オフ。OFF は Cog 非ロード） |
| `FANCODE_ADMIN_ROLE_IDS` | この機能だけの通常管理（任意。`check`／debug。`clear` は HUB_SENIOR） |
| `GENSHIN_CHANNEL_ID` 等 | ゲーム別投稿CH |
| `CHECK_INTERVAL_HOURS` | 巡回間隔（時間）既定 `1` |
| `FANCODE_NEW_BADGE_DAYS` | 🆕／追加日の表示日数（既定 `3`） |

詳細は [ENV.md](./ENV.md)。

---

## 6. 処理上の注意

- トークン・スクレイピング先の秘密はコードに直書きしない
- CH未設定・取得失敗時はログに残し、他ゲームの処理は継続
- 時刻は hub 全体の JST（`HUB_TZ`／`fanpoint.timeutil`）
- 文言トーン・エラーコードの fanpoint 寄せは別タスク（SPEC_BACKLOG P3）

---

## 7. 非目標（本SPECの文書化範囲）

- 新ゲーム追加の製品仕様変更（追加時は CONFIG／ENV を増やす実装作業）
- Web UI
- 公式サイトの公開日時の取得（Bot 検知時刻を正とする）

---

## 8. 受け入れ条件

- [x] 定期チェックが動き、一覧 Embed が更新される
- [x] 新規検知コードに 🆕 と `yyyy/M/d 追加` が出る
- [x] 検知日＋3日後 23:59（JST）を過ぎると 🆕／追加日が消える
- [x] 🎉 の別お知らせは出ない
- [x] `/fancode` の参照・管理コマンドが上記表どおり動く

---

## 9. 改訂履歴

| 日付 | 内容 |
|---|---|
| 2026-11-28 | 一般操作の正本を USER.md へリンク |
| 2026-11-28 | `debug mark-new` で実コード待ちなしに 🆕 確認可 |
| 2026-11-28 | 一覧の 🆕／追加日（3日後23:59 JST）。🎉別通知を廃止 |
| 2026-11-28 | コマンド説明・完了文言を管理者／一般トーンに整理 |
| 2026-11-27 | 権限を HUB_COMMAND_ROLES に。check=通常／clear=上位 |
| 2026-11-27 | 初版。現行実装の文書化（FANPOINT 同規格） |
