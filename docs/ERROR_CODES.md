# エラーコード一覧（運用突き合わせ用）

形式: `{機能略}-{種類略}-{番号}`  
ユーザー向け障害文・管理者向け・ログで **同じコード** を使う。

## 囲い隊ポイント（FP-）

| コード | 意味 |
|---|---|
| FP-STORE-01 | fanpoint.json 読込失敗（空で続行） |
| FP-STORE-02 | fanpoint.json の遅延保存／終了時 flush 失敗 |
| FP-LEDGER-PRUNE-01 | 加点帳簿（ledger／credits）掃除失敗 |
| FP-SHOP-CATALOG-01 | ショップカタログ読込失敗 |
| FP-SHOP-MIGRATE-01 | env→カタログ移行失敗 |
| FP-SHOP-ENV-01 | ショップCH未設定／取得失敗 |
| FP-SHOP-PERM-01 | ショップ設置／自動更新前の Bot チャンネル権限不足 |
| FP-SHOP-PERM-02 | ショップ設置／色・肩書きロール作成前の Bot「ロールの管理」不足 |
| FP-COLOR-PERM-01 | 色の購入／装備前の Bot「ロールの管理」不足 |
| FP-SHOULDER-PERM-01 | 肩書きの購入／装備前の Bot「ロールの管理」不足 |
| FP-CARD-PERM-01 | 自己紹介カード投稿前の Bot 送信／添付権限不足 |
| FP-RESET-PERM-01 | reset でロール解除する前の Bot「ロールの管理」不足 |
| FP-REACT-PERM-01 | 先付けリアクション前の Bot「リアクションの追加」不足 |
| FP-SHOP-SETUP-01 | ショップパネル設置失敗 |
| FP-SHOP-ITEM-01〜11 | 商品CRUD・ロール作成まわり |
| FP-TITLE-DISCARD-01 | 旧称号データ破棄失敗 |
| FP-COLOR-CATALOG-01 | 色商品なし |
| FP-COLOR-MIG-01 | color-migrate がギルド外 |
| FP-COLOR-UI-01 | 色ショップ表示失敗 |
| FP-COLOR-ROLE-01/02 | 色ロール付与／解除失敗 |
| FP-COLOR-SPEND-01 | 色購入の点消費失敗 |
| FP-SHOULDER-UI-01 | 肩書きショップ表示失敗 |
| FP-SHOULDER-ROLE-01/02 | 肩書きロール付与／解除失敗 |
| FP-SHOULDER-SPEND-01 | 肩書き購入の点消費失敗 |
| FP-BAL-01 | 残高表示失敗 |
| FP-OMIKUJI-01 | おみくじ処理失敗 |
| FP-OMIKUJI-02 | おみくじ確率表示失敗 |

| FP-RANK-ME-01 / TOGGLE-01 ほか | ランキング更新／設置／切替／自分表示 |
| FP-HIST-EMPTY-01 / ENV-01 ほか | 履歴投稿・形式・CH |
| FP-POLL-VOTE-01 / EMPTY-01 ほか | アンケート投稿・投票・締め・シード |
| FP-POLL-PERM-01 | アンケート投稿前の Bot 権限不足（送信／@everyone など） |
| FP-POLL-IMPORT-01 | アンケート一括投入の形式不正・空（txt／json） |
| FP-POLL-IMPORT-02 | アンケート一括投入のサイズ／件数上限超過 |
| FP-POLL-IMPORT-03 | アンケート一括投入の添付読み取り失敗 |
| FP-POLL-NEXT-01 | `poll next` の No がプール範囲外 |
| FP-RANK-PERM-01 | ランキング設置前の Bot チャンネル権限不足 |
| FP-PET-GACHA-01 / ALBUM-01 | ガチャ／所持一覧の処理失敗 |
| FP-PET-FILE-01/02 | ガチャ当選／所持一覧の画像ファイル欠落 |
| FP-PET-INDEX-01 / SCAN-01/02 / ADD-01 ほか | ペット管理・index |
| FP-ART-GACHA-01 / ALBUM-01 | 作品ガチャ／作品所持一覧の処理失敗 |
| FP-ART-FILE-01/02 | 作品ガチャ当選／作品所持一覧の画像ファイル欠落 |
| FP-ART-INDEX-01 / SCAN-01/02 / ADD-01 ほか | 作品ガチャ管理・index |
| FP-ART-SUBMIT-ENV-01 | 作品募集の審査CH未設定または取得失敗 |
| FP-ART-SUBMIT-01 | 作品募集の受付・審査投稿失敗 |
| FP-ART-SUBMIT-FILE-01 | 作品募集の添付が空／非対応／展開失敗 |
| FP-ART-SUBMIT-TITLE-01 | 単枚なのにタイトル未入力 |
| FP-ART-SUBMIT-ACCEPT-01 | 作品募集の採用（待機投入）失敗 |
| FP-ART-SUBMIT-REJECT-01 | 作品募集の却下処理失敗 |
| FP-ART-SUBMIT-PERM-01 | 作品募集の採用／却下／submit-show 権限不足 |
| FP-ART-SUBMIT-GONE-01 | 作品募集が見つからない／処理済み |
| FP-ART-SUBMIT-CD-01 | 作品募集の再送クールダウン中 |
| FP-ART-SUBMIT-PREVIEW-01 | 作品募集審査CHの古いプレビュー掃除失敗 |
| FP-CARD-01/02/03 | カード編集／再描画／投稿で Member 取得失敗 |
| FP-CARD-UI-01 / SEAL-UI-01 | カード／シール画面の表示失敗 |
| FP-CARD-SEAL-01 | シール購入処理失敗 |
| FP-CARD-RENDER-01/02/03 | 初回／再描画／投稿前の描画失敗 |
| FP-CARD-POST-01 | 自己紹介CHへの投稿失敗 |
| FP-CARD-CH-01 | 自己紹介チャンネル未設定／取得失敗 |
| FP-SEAL-PREV-01 | シールプレビュー失敗 |
| FP-SEAL-ADD-01 / GIFT-01 / EDIT-01 / REMOVE-01 | シール管理コマンド |
| FP-RENTAL-EXPIRE-01 | 期間特典満了スキャン失敗 |
| FP-RESET-01 | 全体リセットで confirm 未指定 |
| FP-PERM-01 | （参考）上位ロール不足。現行の利用者文言は `ADM_NOT_SENIOR`（コード非表示） |
| FP-PURGE-01 | （予約）一括削除まわり。権限不足は FP-PERM-01 |
| FP-PURGE-02 | `/fanpoint purge` で dry_run=false なのに confirm 未指定 |
| FP-PURGE-03 | `/fanpoint purge` 実行時の内部失敗 |
| FP-DEBUG-01 | 開発用コマンドが無効（ALLOW_DEBUG 未設定） |
| FP-DEBUG-EXPLAIN-01 | explain で user／message_id 未指定 |
| FP-DEBUG-EXPLAIN-02 | explain でメッセージ取得失敗または ID 不正 |
| FP-LAUNCH-01 | 本番切替ジョブ（履歴／reset／プール削除／inbox／パネル）の失敗 |
| FP-LAUNCH-02 | `FANPOINT_LAUNCH_AT` の日時形式不正 |
| FP-LAUNCH-03 | debug `run-launch-cutover` で confirm 未指定 |
| FP-POLL-CLOSE-02 | 手動締め時に進行中アンケートなし |
| FP-POLL-IMPORT-01/02/03 | 一括投入（形式・上限・読取）。上表ファンポイント節も参照 |
| FP-POLL-NEXT-01 | `poll next` の No 範囲外 |
| FP-SEAL-TAKE-01 | シール回収でシール未検出（旧 UNGIFT-01） |
| FP-Q-ENV-01 | 質問箱／運営／公開CH未設定または取得失敗 |
| FP-Q-SETUP-01 | 質問箱パネル設置失敗 |
| FP-Q-EXCLUDE-01 | 除外ロール等で質問送信不可 |
| FP-Q-CD-01 | 質問クールダウン中 |
| FP-Q-COST-01 | 残Pt不足 |
| FP-Q-NAME-01 | 表示名が長すぎる（32超） |
| FP-Q-EMPTY-01 | 質問本文が空 |
| FP-Q-STAFF-01 | 運営CHへの投稿失敗（残Ptは戻す） |
| FP-Q-DM-ENV-01 | ファンレター／コラボ届け先ユーザー未設定 |
| FP-Q-DM-01 | おしーそへのDM配達失敗（日上限は消費しない／有料は返金） |
| FP-Q-ANSWER-01 | 回答処理失敗 |
| FP-Q-REJECT-01 | 却下処理失敗 |
| FP-Q-PERM-01 | 回答／却下の権限不足（人側） |
| FP-Q-PERM-02 | 質問箱パネル設置前の Bot チャンネル権限不足 |
| FP-Q-PERM-03 | 質問送信前のスタッフCHへの Bot 投稿権限不足 |
| FP-Q-PERM-04 | 回答公開前の公開CHへの Bot 投稿権限不足 |
| FP-ART-SUBMIT-PERM-02 | 作品募集審査CHへの Bot 投稿／添付権限不足 |
| FP-Q-GONE-01 | 質問が見つからない／処理済み |


## hub 共通（HUB-）

| コード | 意味 |
|---|---|
| HUB-CMD-01 | 未捕捉のスラッシュ例外（フォールバック） |
| （方針） | Bot 権限不足は **実行前** に止める。操作あり→ephemeral（`bot_perms.ensure_*`）。自動処理→warning ログ（`log_missing_*`）。機能別コードは上表 |
| （確認） | 初回セットアップは `/hub check-perms`（ギルド権限・Intent・設定CH）。エラーコードではなく一覧報告 |

## やってるゲーム（GR-）

| コード | 意味 |
|---|---|
| GR-OFF-01 | 機能オフ |
| GR-PERM-01 | 管理権限不足（操作者） |
| GR-BOT-PERM-01 | setup 前の Bot「ロールの管理」不足 |
| GR-BOT-PERM-02 | setup 前の Bot チャンネル権限不足（送信／リアクション等） |
| GR-ENV-01 | やってるゲームCH未設定／取得失敗 |
| GR-ENV-02 | GAMEROLE_ITEMS が空 |
| GR-PANEL-01 | パネル未設置 |
| GR-PANEL-02 | パネル投稿／編集失敗（既存は再投稿せずリアクション維持） |
| FP-STOCK-PERM-01 | 在庫残りわずか通知前の Bot チャンネル権限不足 |
| GR-STORE-01 | gamerole.json 読込失敗 |
| GR-REACT-01/02 | setup／sync の絵文字付け失敗 |
| GR-STRIP-01 | strip で confirm 不足 |
| GR-STRIP-02/03 | strip がギルド外／個別剥奪失敗 |
| GR-ROLE-01/02 | リアクション時のロール不在／付与解除失敗 |

## BuildCard（BC-）

| コード | 意味 |
|---|---|
| BC-FLEX-01 | 自慢共有の投稿失敗 |
| BC-FLEX-02/03 | 自慢共有ボタン／Modal 例外 |
| BC-FLEX-ENV-01 | 自慢共有先CH未設定／取得失敗 |
| BC-FLEX-IMG-01 | 自慢共有のカード画像取得失敗 |
| BC-ENV-01/02 | setup のCH未設定／取得失敗 |
| BC-SETUP-01 | 案内パネル送信失敗 |
| BC-SETUP-PERM-01 | setup 時の Bot 権限不足 |
| BC-POST-PERM-01 | カード投稿前の Bot 送信／添付権限不足 |
| BC-FLEX-PERM-01 | 自慢共有先への Bot 送信／添付権限不足 |
| BC-STORE-01 | reload（辞書取り直し）失敗 |
| BC-CHECK-01 | check 失敗 |
| BC-PREV-01 | preview／previewall 失敗 |
| BC-API-01 | Enka／UID 取得など API・通信失敗 |
| BC-CARD-01 | カード描画／投稿失敗 |

## FanCode（FC-）

| コード | 意味 |
|---|---|
| FC-PERM-01 | コードCHへの Bot 投稿権限不足（定期・手動チェックの事前警告） |
| FC-PERM-02 | 追加通知のロールメンション権限不足（`mention_everyone`。メンションなしで続行） |
| FC-ROLE-01 | 追加通知用ゲームロールを解決できない／ギルドに無い（メンションなしで続行） |
| FC-CHECK-01 | 手動チェック失敗 |
| FC-STATUS-01 | status 表示失敗 |
| FC-CODES-01 | codes 表示失敗 |
| FC-HIST-01 | history 表示失敗 |
| FC-ENV-01 | clear 対象CH取得失敗 |
| FC-CLEAR-01 | clear の purge 失敗 |
| FC-CLEAR-PERM-01 | clear 実行前の Bot 権限不足（メッセージ管理など） |
| FC-GAME-01 | 不明なゲームキー |
| FC-DEBUG-01/02/03 | debug でコード無し／不一致／一覧更新失敗 |

## 募集 VC（VC-）

| コード | 意味 |
|---|---|
| VC-JOIN-01 | 募集のみ参加トグル失敗 |
| VC-JOIN-02 | 参加リンク発行失敗 |
| VC-ENV-01/02 | 募集設定不足／ボードCH欠落 |
| VC-CREATE-01 | 部屋作成／ボード投稿失敗 |
| VC-MOVE-01 | 作成者の VC 移動失敗 |
| VC-EDIT-01 | 募集編集失敗 |
| VC-TOGGLE-01 | 募集停止／再開失敗 |
| VC-END-01 | 募集終了失敗 |
| VC-MNG-01 | メンバー操作の内部失敗 |
| VC-MNG-PERM-01 | Bot の move_members 不足 |
| VC-MNG-KICK-01 / MOVE-01 | 退出／移動の API 失敗 |
| VC-PANEL-01 | `/recruit panel` 投稿失敗 |
| VC-PANEL-ENV-01 / PERM-01 | panel のCH／権限不足 |
| VC-CREATE-PERM-01 | 募集投稿前のボードCHへの Bot 権限不足 |
| VC-CREATE-PERM-02 | VC作成前のカテゴリへの Bot「チャンネルの管理」等不足 |

## TikTok 通知 Bot（別リポ）

接頭 `TT-`。一覧は [discord-bot-tiktok/docs/ERROR_CODES.md](../../discord-bot-tiktok/docs/ERROR_CODES.md)。

文言トーンは `.cursor/rules/50-bot-messages.mdc`。ユーザー向け障害は柔らかく＋コード、管理者向けは固め＋コード＋次アクション。
