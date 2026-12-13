# 環境変数一覧（discord-bot-hub）

`.env.example` をコピーして `.env` を作る。ここでは意味だけまとめる。  
ポイントの点数ルールは [FANPOINT_POINTS.md](./FANPOINT_POINTS.md)。  
権限の段は [HUB_COMMAND_ROLES.md](./HUB_COMMAND_ROLES.md)／[FANPOINT_COMMAND_ROLES.md](./FANPOINT_COMMAND_ROLES.md)。  
見せ方: [SPEC_DECISIONS.md](./SPEC_DECISIONS.md) §8 — **最小セット**と**フル（任意上書き）**。hub 全体は `HUB_*`。機能のオン／オフは `*_ENABLED`（未設定＝オフ。OFF の Cog はロードしない）。  
アプリログの書き方は [LOGGING.md](./LOGGING.md)。

| 見方 | 置き場 |
|---|---|
| 最小 | 下の §0 と `.env.example` 上半分 |
| フル | §1 以降の各表 と `.env.example` 下半分（コメントアウト） |

---

## 0. 最小セット

起動と本番運用に必要な **トークン・ギルド・機能スイッチ・CH／ロール**だけ。  
点数・上限・秒数・サムネなどは書かなくてよい（コード既定）。

| 区分 | 入れるもの |
|---|---|
| 必須 | `DISCORD_BOT_TOKEN` / `GUILD_ID` |
| hub 全体 | `HUB_TZ` / `HUB_ADMIN_ROLE_IDS` / `HUB_SENIOR_ROLE_IDS`（本番は `HUB_ALLOW_DEBUG=0`） |
| 機能スイッチ | 使う機能だけ `*_ENABLED=1`（§1） |
| ログ | `LOG_LEVEL` 等はそのままで可 |
| FanCode | `FANCODE_ENABLED=1` のとき: 使うゲームの `*_CHANNEL_ID`（使わないものは `0`） |
| BuildCard | `BUILDCARD_ENABLED=1` のとき: `BUILDCARD_CHANNEL_ID` |
| 募集 | `RECRUIT_ENABLED=1` のとき: `VC_PANEL_CHANNEL_ID` / `VC_RECRUIT_CHANNEL_ID` / `VC_CREATE_CATEGORY_ID` |
| fanpoint | `FANPOINT_ENABLED=1` のとき: kind 別 `FANPOINT_CHANNELS_*`、パネル系 CH。使う機能だけ質問箱・絵審査 CH も |
| gamerole | `GAMEROLE_ENABLED=1` のとき: `CHANNEL_ID` / `ITEMS`（と必要なら管理ロール） |

```env
DISCORD_BOT_TOKEN=...
GUILD_ID=...
HUB_ADMIN_ROLE_IDS=...
HUB_SENIOR_ROLE_IDS=...
FANCODE_ENABLED=1
BUILDCARD_ENABLED=1
RECRUIT_ENABLED=1
FANPOINT_ENABLED=1
GAMEROLE_ENABLED=1
FANPOINT_CHANNELS_CHAT=...
FANPOINT_SHOP_CHANNEL_ID=...
FANPOINT_POLL_CHANNEL_ID=...
# 使う機能だけ CH を追加
```

その後 `/fanpoint shop setup` など。テストだけ `HUB_ALLOW_DEBUG=1` を使い、本番前にオフ。

---

## 1. 必須・共通／hub 全体／機能スイッチ（フル）

| 変数 | 意味 | 例・既定 |
|---|---|---|
| `DISCORD_BOT_TOKEN` | Bot トークン（必須） | |
| `GUILD_ID` | サーバー ID（スラッシュ即時反映用。推奨） | `0` でグローバル同期 |
| `LOG_LEVEL` | ログレベル | `INFO` |
| `LOG_RETENTION_DAYS` | ログ保持日数 | `30` |
| `EPHEMERAL_DELETE_SECONDS` | 一部 ephemeral の自動削除秒 | `10` |
| `HUB_TZ` | Bot 全体のタイムゾーン（JST） | `Asia/Tokyo` |
| `HUB_ADMIN_ROLE_IDS` | 通常管理（fanpoint／FanCode／BuildCard／recruit／gamerole） | |
| `HUB_SENIOR_ROLE_IDS` | 上位（削除・purge・clear／strip 本番など）。**未設定＝限定コマンド拒否** | |
| `HUB_ALLOW_DEBUG` | `/fanpoint`・`/buildcard`・`/fancode` の debug（**本番は 0**） | `0` |
| `FANCODE_ENABLED` | FanCode Cog | `0` |
| `BUILDCARD_ENABLED` | BuildCard Cog | `0` |
| `RECRUIT_ENABLED` | 募集（`/recruit`）Cog | `0` |
| `FANPOINT_ENABLED` | 囲い隊ポイント Cog | `0` |
| `GAMEROLE_ENABLED` | やってるゲーム Cog | `0` |
| `FANCODE_ADMIN_ROLE_IDS` | FanCode だけ通常管理できるロール（任意） | 空＝HUB のみ |
| `BUILDCARD_ADMIN_ROLE_IDS` | BuildCard だけ | 空＝HUB のみ |
| `RECRUIT_ADMIN_ROLE_IDS` | 募集だけ | 空＝HUB のみ |
| `FANPOINT_ADMIN_ROLE_IDS` | fanpoint だけ（上位は不可） | 空＝HUB のみ |
| `GAMEROLE_ADMIN_ROLE_IDS` | gamerole だけ（`manage_roles` も可） | 空＝HUB／`manage_roles` |

機能別 ADMIN は [HUB_COMMAND_ROLES.md](./HUB_COMMAND_ROLES.md)。危険操作は常に `HUB_SENIOR`。

---

## 2. FanCode（交換コード）

スイッチは §1 の `FANCODE_ENABLED`。スタッフは `FANCODE_ADMIN_ROLE_IDS`。

| 変数 | 意味 |
|---|---|
| `GENSHIN_CHANNEL_ID` | 原神コード投稿CH |
| `STARRAIL_CHANNEL_ID` | スタレ |
| `ZZZ_CHANNEL_ID` | ゼンゼロ |
| `WUTHERING_CHANNEL_ID` | 鳴潮 |
| `CHECK_INTERVAL_HOURS` | 取得間隔（時間）既定 `1` |
| `FANCODE_NEW_BADGE_DAYS` | 一覧の 🆕／追加日を出す日数（検知日＋N日後 23:59 JST）。既定 `3` |
| `FANCODE_ADDITION_NOTICE_DAYS` | 追加通知（ロールメンション）の自動削除日数。既定 `3` |
| （ロール） | `GAMEROLE_ITEMS` のゲームロールを流用（可視対象にコードCH／親カテゴリ、または label を原神／スタレ／ゼンゼロ／鳴潮等に合わせる） |

---

## 3. BuildCard

スイッチは §1 の `BUILDCARD_ENABLED`。スタッフは `BUILDCARD_ADMIN_ROLE_IDS`。

| 変数 | 意味 | 既定 |
|---|---|---|
| `BUILDCARD_CHANNEL_ID` | ビルドカード生成CH（コードCHと分ける） | |
| `BUILDCARD_FLEX_SHARE_CHANNEL_ID` | 自慢共有先（空なら生成CHと同カテゴリの flex） | |
| `BUILDCARD_FLEX_SHARE_CARD_SECONDS` | 自慢共有・同一カードの冷却秒 | `600` |
| `BUILDCARD_FLEX_SHARE_USER_SECONDS` | 自慢共有・ユーザー全体の冷却秒 | `60` |
| `ENKA_ASSET_RETENTION_DAYS` | Enka 資産の保持日 | `30` |
| `CHARACTER_LEARN_HOURS` | キャラ学習間隔 | `24` |

---

## 4. 募集（`/recruit`）

スイッチは §1 の `RECRUIT_ENABLED`。スタッフは `RECRUIT_ADMIN_ROLE_IDS`。

| 変数 | 意味 | 既定 |
|---|---|---|
| `VC_PANEL_CHANNEL_ID` | 募集パネルCH | |
| `VC_RECRUIT_CHANNEL_ID` | `#募集ボード`（全募集の投稿先） | |
| `VC_RECRUIT_OTHER_CHANNEL_ID` | ボード明示（空なら上にフォールバック） | |
| `VC_CREATE_CATEGORY_ID` | 一時 VC を置くカテゴリ（VC 付き時） | |
| `VC_EMPTY_GRACE_SECONDS` | 人間0人になってから消す猶予 | `10` |
| `VC_VACANT_TIMEOUT_SECONDS` | 誰も入らない部屋の削除 | `300` |
| `VC_CREATE_COOLDOWN_SECONDS` | 連続作成クールダウン | `30` |
| `VC_TEXT_RECRUIT_TTL_SECONDS` | 募集のみの自動終了 | `21600`（`0` で無効） |

---

## 5. 囲い隊ポイント（fanpoint）

Developer Portal で **Message Content / Server Members** Intent をオンにする。  
スイッチ・時刻・管理ロール・debug は §1。

### 5.1 チャンネル

| 変数 | 意味 |
|---|---|
| `FANPOINT_CHANNELS_CHAT` | 雑談・全体質問など（IDカンマ区切り） |
| `FANPOINT_CHANNELS_INFO` | 情報提供・攻略メモ |
| `FANPOINT_CHANNELS_FLEX` | スクショ・自慢 |
| `FANPOINT_CHANNELS_BUILDCARD` | ビルドカード生成 |
| `FANPOINT_CHANNELS_NOTIFY` | 配信通知 |
| `FANPOINT_CHANNELS_GQUESTION` | ゲーム内質問（スレ） |
| `FANPOINT_SHOP_CHANNEL_ID` | ショップ（おみくじ等） |
| `FANPOINT_POLL_CHANNEL_ID` | デイリーアンケート |
| `FANPOINT_RANK_CHANNEL_ID` | ランキング（`/fanpoint rank setup`） |
| `FANPOINT_HISTORY_CHANNEL_ID` | 月次履歴 |
| `FANPOINT_QUESTION_CHANNEL_ID` | 質問箱パネル |
| `FANPOINT_QUESTION_STAFF_CHANNEL_ID` | 質問の運営非公開CH |
| `FANPOINT_QUESTION_PUBLIC_CHANNEL_ID` | 質問の回答公開CH |
| `FANPOINT_QUESTION_DM_USER_ID` | ファンレター／企画・コラボの届け先（おしーそ本人） |
| `FANPOINT_ART_SUBMIT_STAFF_CHANNEL_ID` | 絵募集の審査CH |
| `FANPOINT_CARD_CHANNEL_ID` | プロフィールカード投稿先 |

| kind | 用途 |
|---|---|
| `CHAT` | 雑談など（+1／日50） |
| `INFO` | 情報提供（+5＋リアクション／日5投稿） |
| `FLEX` | スクショ・自慢（+5＋リアクション／日5投稿） |
| `BUILDCARD` | ビルドカード生成（加点なし） |
| `NOTIFY` | 配信通知（リアクション送信のみ・30分） |
| `GQUESTION` | ゲーム内質問（スレ作成+5／返信+2・ユーザー×スレ10） |

### 5.2 ロール・絵文字（fanpoint 専用）

通常管理は §1 の `HUB_*` または `FANPOINT_ADMIN_ROLE_IDS`。上位・debug フラグは `HUB_*`。

| 変数 | 意味 |
|---|---|
| `FANPOINT_QUESTION_ANSWER_ROLE_IDS` | 質問回答／却下・絵募集の採用／却下の追加ロール |
| `FANPOINT_EXCLUDE_ROLE_IDS` | 加点・ショップ対象外 |
| `FANPOINT_EMOJI` | 加点対象絵文字（既定 `👍,🙌,🔥,✨,❤️`） |

### 5.3 アンケート・おみくじ・質問箱

| 変数 | 意味 | 既定 |
|---|---|---|
| `FANPOINT_POLL_HOUR` / `MINUTE` | 日次投稿（JST） | `0` / `0` |
| `FANPOINT_POLL_CLOSE_HOUR` / `MINUTE` | 締め | `23` / `59` |
| `FANPOINT_POLL_POINTS` | 投票1回の点 | `5` |
| `FANPOINT_POLL_MENTION_EVERYONE` | 投稿時 `@everyone`（`1`／未設定＝オン、`0`＝オフ） | オン |
| `FANPOINT_OPS_NOTIFY_CHANNEL_ID` | 在庫残りわずか通知先（未設定＝質問スタッフCH。絵審査には出さない） | |
| `FANPOINT_STOCK_LOW_THRESHOLD` | ペット／絵待機・アンケートプールの残りわずか閾値 | `3` |
| `FANPOINT_OMIKUJI_MIN` / `MAX` | おみくじ範囲 | `1`〜`50` |
| `FANPOINT_QUESTION_COST` | 質問の消費残Pt（毎回） | `100` |
| `FANPOINT_STREAM_REQUEST_COST` | 配信リクエスト消費残Pt | `100` |
| `FANPOINT_LETTER_DAY_MAX` | ファンレター日上限 | `3` |
| `FANPOINT_COLLAB_DAY_MAX` | 企画・コラボ日上限 | `2` |
| `FANPOINT_INQUIRY_DAY_MAX` | お問い合わせ日上限 | `5` |
| `FANPOINT_QUESTION_COOLDOWN_SECONDS` | 再送CD秒 | `60` |

初期アンケートプール: `data/fanpoint_poll_seed.json`（初回起動で投入）。以降の一括は `/fanpoint poll import`（txt／json）

### 5.4 点数上書き（任意）

未設定ならコード既定。変えたいときだけ `.env` に書く。

| 変数 | 既定の意味 |
|---|---|
| `FANPOINT_CHAT_POST` / `CHAT_DAY_MAX` | 1 / 日50 |
| `FANPOINT_INFO_POST` / `INFO_DAY_POSTS` | 5 / 日5投稿 |
| `FANPOINT_FLEX_POST` / `FLEX_DAY_POSTS` | 5 / 日5投稿 |
| `FANPOINT_REACT_RECV` / `REACT_SEND` | 1 / 2 |
| `FANPOINT_NOTIFY_REACTION_SECONDS` | 1800 |
| `FANPOINT_GQUESTION_*` | スレ+5・日3／返信+2・**ユーザー×スレ10**（`REPLY_PER_THREAD`） |
| `FANPOINT_VC_*` | 作成+5・日3／在室+2・日10 |
| `FANPOINT_OMIKUJI_MIN` / `MAX` | 1 / 50 |
| `FANPOINT_RANK_DEBOUNCE_SECONDS` | ランキング更新デバウンス（既定 `3`） |
| `FANPOINT_SAVE_DEBOUNCE_MS` | `fanpoint.json` 書き込みデバウンス（既定 `1000`。`0` で即時）。課金・管理・終了時は flush |
| `FANPOINT_LEDGER_KEEP_DAYS` | 投稿／リアクション取り消し用帳簿の保持日数（既定 `90`） |
| `FANPOINT_LEDGER_PRUNE_INTERVAL_HOURS` | 帳簿掃除の最短間隔（時間・既定 `6`） |

### 5.5 ショップ・カード・シール

商品の正は `storage/fanpoint_shop.json`（`/fanpoint shop …`）。

| 変数 | 意味 | 既定 |
|---|---|---|
| `FANPOINT_COLOR_RENTAL_PRICE_DEFAULT` | 色の期間値段既定 | `30` |
| `FANPOINT_COLOR_PRICE_DEFAULT` | 色の常設値段既定 | `100` |
| `FANPOINT_SHOULDER_RENTAL_PRICE_DEFAULT` | 肩書きの期間値段既定 | `100` |
| `FANPOINT_SHOULDER_PRICE_DEFAULT` | 肩書きの常設値段既定 | `300` |
| `FANPOINT_RENTAL_SECONDS` | 期間色・肩書きの有効秒 | `604800` |
| `FANPOINT_CARD_REGEN_PRICE` | カード再生成の消費Pt | `40` |
| `FANPOINT_CARD_GAMES_MAX` | 好きなゲーム最大字 | `40` |
| `FANPOINT_CARD_ACTIVITY_MAX` | 活動時間最大字 | `40` |
| `FANPOINT_CARD_BLURB_MAX` | ひとこと最大字（旧 `FANPOINT_CARD_INTRO_MAX` 互換） | `40` |
| `FANPOINT_CARD_SEAL_MAX` | カード上シール上限 | `5` |
| `FANPOINT_CARD_SHOULDER_MAX` | カード上肩書きチップ上限 | `3` |
| `FANPOINT_CARD_DEMO_SEED` | `1` で仮シール投入（**本番は 0**） | `0` |
| `FANPOINT_SEAL_DIR` | シール画像ディレクトリ | `storage/fanpoint_seals` |
| `FANPOINT_SEAL_SIZE_PX` | シール処理サイズ | `256` |
| `FANPOINT_SEAL_PRICE_DEFAULT` | シール値段既定 | `30` |
| `FANPOINT_SEAL_ADD_MAX_PER_COMMAND` | seal add 1回の最大枚数 | `20` |
| `FANPOINT_INBOX_DIR` | 本番切替用の一括取込フォルダ（`pet_`／`art_<id>_`／`seal_gift_<カテゴリ>_`／`seal_shop_`） | `storage/fanpoint_inbox` |
| `FANPOINT_LAUNCH_AT` | 本番切替の実行時刻（JST・分まで。空＝無効）。例 `2026-12-31T23:59`。起動時に期限過ぎ＆未実行なら1回実行 | 空 |

inbox シールのカテゴリ／売可否はファイル名で決める（env なし）。`seal_gift_試用_ほし.png`＝gift・カテゴリ試用／`seal_shop_桜.png`＝ショップ売。

色・肩書き・シール購入／カード装備の Select は **25件超で前へ／次へ**（カタログ順のままページ分割）。

### 5.6 ペットガチャ

| 変数 | 意味 | 既定 |
|---|---|---|
| `FANPOINT_PET_DIR` | ペット画像ディレクトリ | `storage/fanpoint_pets` |
| `FANPOINT_PET_COST` | 1回の消費pt | `50` |
| `FANPOINT_GACHA_FRAME_PATH` | ペット／作品ガチャ共通のポラロイド枠 PNG（旧 `FANPOINT_PET_GACHA_FRAME_PATH` も可） | `fanpoint/assets/gacha_frame.png` |
| `FANPOINT_GACHA_ANNOUNCE_CHANNEL_ID` | ガチャ更新お知らせ（未設定＝CHAT先頭） | |
| `FANPOINT_PET_GACHA_COOLDOWN_SECONDS` | 連打防止秒 | `3` |
| `FANPOINT_PET_MAX_BYTES` | 取り込み最大バイト | `10485760` |
| `FANPOINT_PET_THUMB_MAX_PX` / `THUMB_JPEG_QUALITY` | サムネ | `96` / `55` |
| `FANPOINT_PET_ALBUM_PAGE_SIZE` | 所持1ページ枚数 | `5` |
| `FANPOINT_PET_POOL_MAX` | ガチャ排出中の最大枚数 | `100` |
| `FANPOINT_PET_MONTHLY_PROMOTE_MAX` | 待機→ガチャの月次上限 | `10` |
| `FANPOINT_PET_ADD_MAX_PER_COMMAND` | pet add 1回の最大枚数（zip・初回向け） | `100` |
| `FANPOINT_PET_SAVE_UNTIL_DAYS` | 保存期限（日） | `7` |
| `FANPOINT_PET_DM_ID_MAX` | 案内DM記録上限／ユーザー | `100` |

### 5.7 みんなの書いた絵ガチャ・募集

正は [FANPOINT_ART_GACHA_SPEC.md](./FANPOINT_ART_GACHA_SPEC.md)。

| 変数 | 意味 | 既定 |
|---|---|---|
| `FANPOINT_ART_DIR` | 絵画像ディレクトリ | `storage/fanpoint_art` |
| `FANPOINT_ART_COST` | 1回の消費pt | `50` |
| `FANPOINT_ART_ACCEPT_POINTS` | 絵採用時の付与 Pt | `20` |
| `FANPOINT_ART_ACCEPT_DAY_MAX` | 採用 Pt の日上限（**投稿日**基準） | `3` |
| `FANPOINT_ART_GACHA_COOLDOWN_SECONDS` | 連打防止秒 | `3` |
| `FANPOINT_ART_MAX_BYTES` | 取り込み最大バイト | `10485760` |
| `FANPOINT_ART_THUMB_MAX_PX` / `THUMB_JPEG_QUALITY` | サムネ | `96` / `55` |
| `FANPOINT_ART_ALBUM_PAGE_SIZE` | 所持1ページ枚数 | `5` |
| `FANPOINT_ART_POOL_MAX` | ガチャ排出中の最大枚数 | `100` |
| `FANPOINT_ART_MONTHLY_PROMOTE_MAX` | 待機→ガチャの月次上限 | `10` |
| `FANPOINT_ART_ADD_MAX_PER_COMMAND` | 運営 art add 1回の最大枚数（zip・初回向け） | `100` |
| `FANPOINT_ART_SUBMIT_MAX_PER_COMMAND` | メンバー絵募集 1回の最大枚数 | `10` |
| `FANPOINT_ART_SAVE_UNTIL_DAYS` | 保存期限（日） | `7` |
| `FANPOINT_ART_DM_ID_MAX` | 案内DM記録上限／ユーザー | `100` |
| `FANPOINT_ART_SUBMIT_DIR` | 審査中一時ファイル | `storage/fanpoint_art_submits` |
| `FANPOINT_ART_SUBMIT_COOLDOWN_SECONDS` | 絵募集の再送CD秒 | `60` |
| `FANPOINT_ART_SUBMIT_TITLE_MAX` | 単枚タイトル最大字 | `64` |
| `FANPOINT_ART_SUBMIT_PREVIEW_KEEP_DAYS` | 審査CHで採用／却下後に画像を残す日数 | `90` |

---

## 6. やってるゲーム（gamerole）

スイッチは §1 の `GAMEROLE_ENABLED`。スタッフは `GAMEROLE_ADMIN_ROLE_IDS`（または `manage_roles`）。

| 変数 | 意味 | 既定 |
|---|---|---|
| `GAMEROLE_CHANNEL_ID` | 「やってるゲーム」CH | |
| `GAMEROLE_ITEMS` | `emoji:roleId:label[:visId…]` カンマ区切り | |

この CH は fanpoint 加点対象に入れない。パネル id は `storage/gamerole.json`。権限は Discord 手設定（[SERVER_LAYOUT.md](./SERVER_LAYOUT.md)）。

---

## 7. 改訂履歴

| 日付 | 内容 |
|---|---|
| 2026-11-28 | 機能別 `*_ADMIN_ROLE_IDS`（FanCode／BuildCard／recruit／fanpoint。gamerole 既存） |
| 2026-11-28 | 全機能 `*_ENABLED` を §1 に集約。OFF は Cog 非ロード。旧 env 互換を削除 |
| 2026-11-28 | hub 全体 env を `HUB_*` に（ADMIN／SENIOR／TZ／ALLOW_DEBUG） |
| 2026-11-28 | §0 最小セットを先頭へ。`.env.example` を最小／フル二段に（DECISIONS §8） |
