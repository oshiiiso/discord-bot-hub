"""やってるゲームの文言。"""

# スラッシュ説明（管理者向け・短く）
MSG_CMD_GROUP = "やってるゲーム（管理）"
MSG_CMD_SETUP = "パネルを設置／本文更新する（既存は編集のみ）"
MSG_CMD_SYNC = "欠けているリアクションを付け直す"
MSG_CMD_STATUS = "登録中のゲーム定義を表示する"
MSG_CMD_STRIP = "ゲームロールだけ全メンバーから外す"

# リアクションパネル（文言はセクション分け。ゲーム行は GAMEROLE_ITEMS）
MSG_PANEL_TITLE = "🎮 **やってるゲーム**"
MSG_PANEL_INTRO = (
    "遊んでるゲームのスタンプを押してね。\n"
    "スタンプを押すと、そのゲームの部屋が表示されるよ"
)
MSG_PANEL_SECTION_LIST = "■ ゲーム一覧"
MSG_PANEL_SECTION_RULES = "■ きまり"
MSG_PANEL_RULE_HIDE = "不要になったらスタンプを外すと、部屋がまた非表示になるよ"
MSG_PANEL_RULE_RECRUIT = (
    "そのゲームで募集が出ると、ロールにメンション通知が届くことがあるよ"
)

ADM_DISABLED = "失敗： やってるゲーム機能がオフ（`GR-OFF-01`）"
ADM_NOT_ADMIN = "失敗： 管理権限がない（`GR-PERM-01`）"
ADM_NO_CHANNEL = "失敗： やってるゲームCH未設定または取得失敗（`GR-ENV-01`）"
ADM_NO_ITEMS = "失敗： GAMEROLE_ITEMS が空（`GR-ENV-02`）"
ADM_SETUP_OK = "完了： やってるゲームパネルを設置｜更新した（既存は編集のみ・リアクション維持）"
ADM_SYNC_OK = "完了： パネルのリアクションを再同期した（付け直し {count}）"
ADM_NO_PANEL = "失敗： パネルが未設置。先に `/gamerole setup`（`GR-PANEL-01`）"
ADM_STATUS = "登録 {count} 件\n{preview}"
ADM_STATUS_EMPTY = "完了： 登録ゲームなし"
ADM_STRIP_DRY = "dry-run： ゲームロール対象メンバー延べ {members} 人｜ロール種 {roles} 件"
ADM_STRIP_NEED_CONFIRM = (
    "失敗： 本番実行には confirm: true が必要（`GR-STRIP-01`）\n"
    "対象ロール： {roles} 件"
)
ADM_STRIP_DONE = "完了： ゲームロールを外した（成功 {ok}｜失敗 {fail}）"
ADM_FAIL = "失敗： {detail}（`{code}`）"
