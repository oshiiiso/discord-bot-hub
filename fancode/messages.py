"""FanCode のユーザー／管理者向け文言。"""

# --- 一般向け ---
MSG_PING = "応答したよ（{ms}ms）"
MSG_GROUP_DESCRIPTION = "交換コードの確認と通知"
MSG_CMD_PING = "応答速度を確認する"
MSG_CMD_STATUS = "最終確認・次回チェック・件数を見る"
MSG_CMD_CODES = "いま有効な交換コードを一覧する"
MSG_CMD_HISTORY = "コードの追加・削除履歴を見る"
MSG_OPT_TARGET_ONE = "ゲーム"
MSG_OPT_COUNT = "件数（既定10）"
MSG_STATUS_TITLE = "交換コードの稼働状況"
MSG_HISTORY_TITLE = "【{name}】履歴（直近{count}件）"
MSG_HISTORY_ADDED = "追加"
MSG_HISTORY_REMOVED = "削除（期限切れ）"
MSG_NO_HISTORY = "【{name}】の履歴はまだないよ"

# --- 管理向け ---
MSG_CMD_CHECK = "全ゲームのコードを今すぐ確認する"
MSG_CMD_CLEAR = "コードCHのメッセージと保存データを消す"
MSG_OPT_TARGET = "対象ゲーム（未指定なら全ゲーム）"
MSG_OPT_AMOUNT = "消すメッセージ件数（既定100）"
MSG_CHOICE_ALL = "全ゲーム"
MSG_SCOPE_ALL = "全ゲーム"
MSG_CHECK_DONE = "完了： 手動チェックした"
MSG_CLEAR_DONE = "完了： {scope}のメッセージと保存データを消した"
MSG_UNKNOWN_GAME = "失敗： ゲームキー `{target}` は無い（`FC-GAME-01`）"
ADM_CHECK_FAIL = "失敗： 手動チェックに失敗した（`FC-CHECK-01`）"
ADM_CLEAR_CH_MISSING = "失敗： 対象チャンネルが見つからない（`FC-ENV-01`）"
ADM_CLEAR_FAIL = "失敗： チャンネル削除に失敗した（`FC-CLEAR-01`）"
MSG_ERR_GENERIC = (
    "うまくいかなかったみたい…ちょっと待って、もう一度試してみてね。\n"
    "直らないときは、このコードを管理者に教えてね。\n"
    "エラーコード: `{code}`"
)
MSG_STATUS_NEXT_MIN = "あと約{minutes}分"
MSG_STATUS_NEXT_SOON = "まもなく実行"
MSG_STATUS_NEVER = "未実行"
MSG_STATUS_UNKNOWN = "不明"
MSG_STATUS_LINE = (
    "**【{name}】** 有効コード {count}件 ｜ 最終確認: {last} ｜ 次回チェック: {next}"
)

# 一覧の新規表示（検知から NEW_BADGE_DAYS 日後 23:59 JST まで）
MSG_NEW_ICON = "🆕"
MSG_LIST_BULLET = "🔸"
MSG_NEW_SECTION = "✨ 新着"
MSG_OTHER_SECTION = "その他"
# Discord は文字色不可のため、赤丸＋太字で目立たせる
MSG_NEW_ADDED = "**🔴 {date} 追加**"

# 追加時の短い通知（ゲームロールメンション・数日で自動削除）
MSG_ADDITION_NOTICE = (
    "{mention}新しい交換コードがついたよ（{count}件）\n"
    "{codes}\n"
    "くわしくはこのチャンネルの一覧を見てね"
)
MSG_ADDITION_NOTICE_NO_ROLE = (
    "新しい交換コードがついたよ（{count}件）\n"
    "{codes}\n"
    "くわしくはこのチャンネルの一覧を見てね"
)

# debug
MSG_CMD_DEBUG = "検証用（HUB_ALLOW_DEBUG=1）"
MSG_CMD_DEBUG_MARK_NEW = "保存済みコードに🆕を付けて一覧を更新する"
MSG_CMD_DEBUG_CLEAR_NEW = "保存済みコードの🆕を外して一覧を更新する"
MSG_OPT_DEBUG_CODE = "コード（空なら先頭1件）"
MSG_DEBUG_MARK_NEW_OK = "完了： `{code}` に🆕を付けた（{name}）"
MSG_DEBUG_CLEAR_NEW_OK = "完了： `{code}` の🆕を外した（{name}）"
MSG_DEBUG_NO_CODES = "失敗： 保存済みコードが無い。先に `/fancode check`（`FC-DEBUG-01`）"
MSG_DEBUG_CODE_MISSING = "失敗： コード `{code}` は保存データに無い（`FC-DEBUG-02`）"
MSG_DEBUG_EDIT_FAIL = "失敗： 一覧メッセージの更新に失敗した（`FC-DEBUG-03`）"
