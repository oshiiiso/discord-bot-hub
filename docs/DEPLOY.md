# 本番反映手順（VPS）

GitHub へタグ／ブランチを上げたあと、**SSH は人手**、この順で反映する。  
パス・サービス名は環境に合わせて読み替える（初回だけ下表を埋める）。

| 項目 | 値（例） | このサーバ |
|---|---|---|
| アプリディレクトリ | `/opt/discord-bot-hub` | `/root/discord-bot-hub` |
| サービス名（systemd） | `hubbot` | `hubbot`（旧名 `oshiiisobot` → 改名可） |
| 実行ユーザー | `bot` など | `root` |
| リモート名 | `origin` | `origin` |
| 既定ブランチ | `main` / `develop` | `develop`（当面） |

---

## 0. 反映前（ローカル／GitHub）

1. 変更をコミットし、`develop` または作業ブランチでテストする  
2. リリース用に `main` へマージ（方針どおり）  
3. タグを切って push する（例）

```bash
git tag v0.x.y
git push origin main
git push origin v0.x.y
```

※ このリポジトリでは **まだ push していない段階**でも、手順書だけ先に使える。

---

## 1. SSH 接続後（本番）

```bash
# アプリへ移動
cd /root/discord-bot-hub   # ← 実パスに置換

# 状態確認
git status
git remote -v
sudo systemctl status hubbot --no-pager
```

作業前に dirty がないこと。`.env` や `storage/` が untracked／modified でも、**コミット対象にしない**。

---

## 2. コード取得

タグ指定が安全（例: `v0.x.y`）。ブランチ追従でも可。

```bash
git fetch --tags origin

# タグで止める場合
git checkout v0.x.y

# または main の先端
# git checkout main
# git pull --ff-only origin main
```

取得後:

```bash
git log -1 --oneline
git describe --tags --always
```

---

## 3. 依存関係（requirements が変わったときだけ）

```bash
# venv を使っている場合
source .venv/bin/activate   # または実環境の activate
pip install -r requirements.txt
```

変わっていなければスキップ可。

---

## 4. 環境変数

`.env` は Git 管理外。**今回のリリースノート／PR で追加・改名された変数だけ**確認する。

```bash
# 例: 差分の手がかり（リポジトリ側の例）
diff -u .env.example .env | less
# または
grep -E '^[A-Z0-9_]+=' .env.example
```

不足があれば追記して保存（値は本番用）。  
今回の `vc_manager`→`recruit` リネーム単体では **新しい env キーは不要**（既存 `VC_*` のまま）。

---

## 5. 簡易チェック（再起動前・任意）

```bash
source .venv/bin/activate
python -c "from config import COG_EXTENSIONS; print(COG_EXTENSIONS)"
python -c "import recruit, cogs.recruit; print('ok')"
```

`cogs.recruit` が出て、`cogs.vc_manager` がリストに無いこと。

---

## 6. サービス再起動

```bash
sudo systemctl restart hubbot
sudo systemctl status hubbot --no-pager
```

ログ:

```bash
# journald の場合
sudo journalctl -u hubbot -n 80 --no-pager

# またはアプリの logs/
tail -n 80 logs/*.log
```

確認ポイント:

- `RecruitCog` / `cogs.recruit` のロード成功  
- `vc_manager` / `ModuleNotFoundError` が無い  
- Discord にオンライン表示

---

## 7. Discord 側の確認

| 確認 | 内容 |
|---|---|
| `/hub check-perms` | 招待権限・Intent・設定CHの不足がないこと（初回／権限変更後） |
| `/recruit` | パネル設置など従来どおり |
| 既存の募集パネル／埋め込み | `custom_id` は `vc:*` のままなので、**貼り直し不要**が基本 |
| 動作 | VC 付き作成・募集のみ・参加／終了 |

スラッシュが出ない・古い場合のみ、Bot 再起動後にギルド同期を待つ。専用 sync コマンドがある構成ならそれを実行（無ければ再起動で十分なことが多い）。

---

## 8. ロールバック

問題が出たら直前タグへ戻す。

```bash
cd /root/discord-bot-hub
git fetch --tags origin
git checkout v0.x.(前)
sudo systemctl restart hubbot
sudo systemctl status hubbot --no-pager
```

`.env` と `storage/` は触らない（戻す必要はほぼ無い）。

---

## 9. 本番投入前チェックリスト（全タスク完了後）

**SPEC_BACKLOG の未完了がすべて終わってから**使う。途中リリースでは使わない。

### コード・プロセス

- [ ] 対象タグ／`main` を checkout 済み（§2）
- [ ] `requirements.txt` 反映済み（変わったとき）
- [ ] プロフィールカード用フォント（Ubuntu: `fonts-noto-cjk`。無いと自己紹介などが □ になる）
- [ ] Bot 再起動・ログに Cog ロード成功（§6）
- [ ] スラッシュがギルドに出る（古いなら同期待ち／再起動）

### env／チャンネル／ロール（[ENV.md](./ENV.md) 最小セット）

- [ ] `DISCORD_BOT_TOKEN` / `GUILD_ID`
- [ ] 機能スイッチ: 使うものだけ `FANCODE`／`BUILDCARD`／`RECRUIT`／`FANPOINT`／`GAMEROLE` の `*_ENABLED=1`
- [ ] `HUB_ADMIN_ROLE_IDS` / `HUB_SENIOR_ROLE_IDS`（上位は必須・空なら限定コマンド全拒否）
- [ ] fanpoint: 加点 CH・交換所／アンケート／ランキング等の CH（`#2択アンケート（毎日開催）` で Bot の @everyone 可）
- [ ] 質問箱: パネル／スタッフ／公開 CH、`FANPOINT_QUESTION_DM_USER_ID`（レター・コラボ）、回答ロール（使うなら）
- [ ] 絵募集: `FANPOINT_ART_SUBMIT_STAFF_CHANNEL_ID`（運営のみ閲覧）
- [ ] 募集: `VC_PANEL`／`VC_RECRUIT`／`VC_CREATE_CATEGORY`（必要なら `VC_RECRUIT_OTHER`）
- [ ] gamerole: `GAMEROLE_CHANNEL_ID` / `GAMEROLE_ITEMS`
- [ ] **本番は** `HUB_ALLOW_DEBUG=0` / `FANPOINT_CARD_DEMO_SEED=0`

### パネル再設置（必要なら）

値段・説明文はパネル生成時固定 → 変更後は再 setup。在庫0のボタン `disabled` はプール／カタログ変更時に自動更新（setup 不要）。

- [ ] **`/hub setup`**（一括）または個別: `/fanpoint shop|rank|question setup`・`/recruit panel`・`/gamerole setup`・`/buildcard setup`

### Discord 動作（抜粋）

- [ ] [MANUAL_TEST_QUICK.md](./MANUAL_TEST_QUICK.md)（ガチャ待機→排出含む）
- [ ] `/fanpoint purge` は dry_run のみ試し、本番データでは confirm しない

### 運用メモ

- [ ] [SERVER_LAYOUT.md](./SERVER_LAYOUT.md) §7（審査・質問の役割）を運営と共有
- [ ] ようこそ／ルールを [WELCOME_RULES.md](./WELCOME_RULES.md) に合わせて更新（DM許可・ショップ・やってるゲーム）
- [ ] **ストレージ**（DECISIONS §12）: VPS の `storage/` をたまに容量確認。本番カタログの自動削除なし。テスト掃除だけ `/fanpoint purge`（confirm 注意）。提出一時は審査後に Bot が消す／審査CH添付は既定90日で外れる

---

## 10. 年末切替直前の一回限り pull（任意）

機能を GitHub に載せる前でも、**スクリプトと cron の仕込みだけ先に**してよい。  
本番コードの pull は `storage/.launch_pull_enable` を置くまで走らない。

1. スクリプト: [`scripts/vps_pull_restart_once.sh`](../scripts/vps_pull_restart_once.sh)  
   （未 push なら WinSCP／SCP で VPS の `scripts/` へコピーして `chmod +x`）
2. WinSCP でリポジトリ直下に **`.env.honban`** を置く（git 管理外）。  
   - `FANPOINT_LAUNCH_AT` は **コメントを外して未来時刻**（例 `2026-12-31T23:59`）  
   - スクリプト実行時に現行 `.env` → `.env.pre_launch.bak`、`.env.honban` → `.env` に入れ替え
3. crontab（サーバが JST・`FANPOINT_LAUNCH_AT` の数分前）:

```cron
57 23 31 12 * root /root/discord-bot-hub/scripts/vps_pull_restart_once.sh >>/root/discord-bot-hub/logs/launch_pull.log 2>&1
```

4. 切替準備が整い、**main 反映・inbox・`.env.honban` が揃ってから**有効化:

```bash
touch /root/discord-bot-hub/storage/.launch_pull_enable
```

5. 実行後は `.launch_pull_done` が付き、enable は消える（二度目はスキップ）。

**`FANPOINT_LAUNCH_AT` は手実行コマンドではない。** `.env` に書いておけば、時刻到達後に Bot のスケジューラ／起動キャッチアップが **一回だけ**切替ジョブを走る（`/fanpoint debug run-launch-cutover` は緊急・検証用）。OS の `reboot` は不要（`hubbot` 再起動のみ）。

---

## リネーム履歴（`vc_manager` → `recruit`）

| 項目 | 対応 |
|---|---|
| パッケージ | `recruit/`（旧 `vc_manager/` は **削除済み**） |
| Cog | `cogs.recruit` / `RecruitCog`（旧 `cogs.vc_manager` なし） |
| 旧モジュール `vc_manager/recruit.py` | `recruit/board.py` |
| `custom_id` | **変更なし**（`vc:*`） |
| ストレージ JSON | パス変更なし |

---

## 改訂履歴

| 日付 | 内容 |
|---|---|
| 2026-12-13 | §10 切替直前の一回限り pull スクリプト／cron（enable フラグ） |
| 2026-12-01 | 本番例を `/root/discord-bot-hub`・サービス名 `hubbot` に更新（旧 `oshiiisobot`） |
| 2026-11-28 | docs 整理（監査系削除・ガチャ通しを MANUAL に統合） |
| 2026-11-28 | §18: `vc_manager/` 削除済みを明記。廃止スクリプト削除 |
| 2026-11-28 | 運用メモにストレージ監視（DECISIONS §12） |
| 2026-11-27 | §9 本番投入前チェックリスト（全タスク完了後用） |
| 2026-11-25 | 初版。タグ取得→再起動の標準手順と recruit リネーム特記 |
