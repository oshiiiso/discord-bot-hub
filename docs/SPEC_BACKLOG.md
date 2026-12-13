# 仕様書・改修バックログ

見本規格: [FANPOINT_SPEC.md](./FANPOINT_SPEC.md)  
ルール: リポジトリ親の `.cursor/rules/40-feature-specs.mdc`

囲い隊ポイント実装と並行して、他機能の修正・仕様書化も進めてよい（ブロックしない）。

## 仕様書（同規格へ）

- [x] **FanCode** … `FANCODE_SPEC.md`（現行実装の文書化。2026-11-27）
- [x] **BuildCard** … `BUILDCARD_SPEC.md`（自慢共有を確定。全体の網羅は今後追記可）
- [x] **VC マネージャ** … `VC_SPEC.md`（ゲーム選択・募集振り分けを含む）
- [x] **やってるゲーム** … `GAMEROLE_SPEC.md`（実装前・確定）
- [x] **部屋割り・権限** … `SERVER_LAYOUT.md`（Discord 手設定の正）
- [x] **ポイント変動早見** … `FANPOINT_POINTS.md`（獲得／消費／戻しの一覧。修正はここ→SPEC）
- [x] **旧・仕様後日の一括確定** … [SPEC_DECISIONS.md](./SPEC_DECISIONS.md)（2026-11-27）
- [x] 必要なら各 SPEC から `USER.md` への参照を整理（2026-11-28。P3 と同）
- [ ] 新規機能は実装前に必ず SPEC を確定してから入る（運用ルール）

## 機能改修（実装タスク）

- [x] **スラッシュオプションの日本語併記を揃える**（hub）
- [x] **Bot 文言トーン統一**（囲い隊ポイント／カード／シール中心。横断は §14）
- [x] **エラーコード棚卸し（fanpoint）** … [ERROR_CODES.md](./ERROR_CODES.md)
- [x] **やってるゲーム（gamerole）実装**
- [x] **BuildCard 投稿順** … Components V2（ヘッダ → 画像 → フッター → ボタン）
- [x] **自慢CHへ共有ボタン（BuildCard）**
- [x] **肩書きロールへ置換（称号廃止）**
- [x] **ペットガチャ A／B** … スキャン・ガチャ／所持・待機・promote／月次など
- [x] **みんなの書いた絵ガチャ** … `FANPOINT_ART_GACHA_SPEC.md` どおり実装済
- [x] **ガチャ保存名＋タイトル** … `{ID}.ext`／`{ID}_{名前}.ext`、`add` の `title`／zip `title_from_filename`
- [x] **ショップ／ガチャ表記** … Discord 名「囲い隊ポイント交換所」。セクション「ガチャ」。ボタン「おしーそペットガチャ／所持」
- [x] **質問箱** … SPEC §C 確定・実装
- [x] **設置コマンド整理** … `rank`／`shop`／`question` サブグループ
- [x] **プロフィールカード** … 初回無料／再生成課金。枠・背景・シール
- [x] **pet-add／seal-add の zip／1枚化**
- [x] **投稿フレーム（画像枠）** … 見送り・廃止
- [x] **VC 募集のゲーム振り分け** … 共通 `#募集ボード`＋ロールメンション
- [x] **エフェメラル Select の固定 custom_id 見直し**
- [x] **テスト／開発データの一括削除** … `FANPOINT_PURGE_SPEC`＋`/fanpoint purge`
- [x] **危険コマンドのロール制限棚卸し** … `FANPOINT_COMMAND_ROLES.md`

## 未完了（優先度つき）

**本番反映は本バックログの未完了がすべて終わってから**（途中リリースしない）。  
方針の正（旧「仕様後日」含む）: [SPEC_DECISIONS.md](./SPEC_DECISIONS.md)  
優先度は着手順のみ: **P1** 横断点検 → **P2** 整備実装 → **P3**（… → ようこそ文言 → **§18 不要削除** → **§17 バグ確認**）

### P1／P2

（横断点検・権限寄せ・env／ログ／ガチャ演出などは DECISIONS どおり完了済み。詳細は改訂履歴・各 SPEC）

### P3（仕様確定済→実装／余裕）

- [x] **ストレージ肥大の監視・掃除方針** … DECISIONS §12（自動削除なし。purge はテスト用）
- [x] **全体見直しの「低・整備」残り** … DECISIONS §13（pets/arts 共通化・VC・shop setup 明記など）
- [x] **tiktok／他 Bot の文言・エラーコード棚卸し** … DECISIONS §14。BC／FC／VC／GR を ERROR_CODES に転記＋障害コード付与。tiktok は messages／ERROR_CODES 新設（2026-11-28）
- [x] **各 SPEC → USER.md 参照の整理** … メンバー操作の正本を USER.md に明示。各 SPEC 先頭からリンク。gamerole 節を USER に追加（2026-11-28）
- [x] **ようこそ／ルール・案内カテゴリの文言** … DECISIONS §15。[WELCOME_RULES.md](./WELCOME_RULES.md)（2026-11-28）
- [x] **不要ファイル・未使用の削除** … DECISIONS §18。`vc_manager/` は recruit へ改名削除済。廃止 `scripts/gen_omikuji_fortunes.py` 削除。参照ゼロの運用ツール（`tools/*`・モック生成）は残す（2026-11-28）
- [x] **コードベース全体のバグ確認（最終）** … DECISIONS §17。pytest 172／import OK。直した: `/hub check-perms` 先 defer、`/fancode clear` 実行前権限、USER の `HUB_ALLOW_DEBUG`、shop refresh の Thread 判定。Discord 通しは [MANUAL_TEST_QUICK.md](./MANUAL_TEST_QUICK.md)／DEPLOY §9（人手）（2026-11-28）

### 次フェーズ（本番ゲート後・任意順）

P3 完了後の追加タスク。**初回本番反映をブロックしない**。

- [ ] **Pt の見直し** … 獲得／消費／日上限・ショップ値段のバランス再検討。正本は [FANPOINT_POINTS.md](./FANPOINT_POINTS.md) → 確定後に `FANPOINT_SPEC`／env／実装を揃える。**含めたい試験運用**: 絵を送るの**採用時 Pt**（却下なし・点数／日上限もここで決める → `FANPOINT_ART_GACHA_SPEC`／実装）

## 完了

- [x] 囲い隊ポイント … `FANPOINT_SPEC.md`（規格の正）
- [x] `/fanpoint reset` / `reset-user` … scope 分割（Pt／所持／色肩書き／全部）。個別回収は `pet take` / `seal take`
- [x] `docs/USER.md` 囲い隊ポイント（自己紹介カード・シール）
