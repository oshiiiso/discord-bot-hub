"""囲い隊ポイントの文言。ユーザー向けはやわらかく、管理向けは事実先出しの短文。"""


# --- ユーザー向け ---
MSG_OMIKUJI_RESULT = (
    "🎋 **おみくじ**（毎日1回無料）\n"
    "**{rank}**\n"
    "{text_block}\n"
    "きょうのポイント **+{pts} Pt**"
)
MSG_OMIKUJI_DONE = (
    "🎋 **おみくじ**（毎日1回無料）\n"
    "きょうはもう引いてるよ\n"
    "**{rank}**\n"
    "{text_block}\n"
    "（**{pts} Pt**）またあしたね"
)

MSG_OMIKUJI_DENIED = "いまはおみくじを使えないみたい"
MSG_BTN_OMIKUJI_RATES = "確率"
MSG_EMOJI_OMIKUJI_RATES = "📊"
MSG_OMIKUJI_RATES = (
    "🎋 **おみくじの確率**（**{lo}〜{hi} Pt**）\n"
    "```\n"
    "{rows}\n"
    "```\n"
    "運勢の一言は結果に合わせてランダムだよ"
)
# 等幅用（rank は全角スペースで桁揃え済み）
MSG_OMIKUJI_RATES_ROW = "{rank}  {pct:>3}%   {pts_lo:>4}〜{pts_hi:>4} Pt"



MSG_POLL_THANKS = "✅ 回答ありがとう！\n**+{pts} Pt** ゲットだよ"
MSG_POLL_CHANGED = "🔄 回答を変更したよ"
MSG_POLL_CLOSED = "🔒 このアンケートはもう締めきったよ"
MSG_POLL_STALE = "この投稿のアンケートはもう終わってるよ。新しい方に答えてね"
MSG_POLL_DENIED = "このアンケートには答えられないみたい"
MSG_POLL_HEADER = "📊 **{day} の2択アンケート**"
MSG_POLL_HEADER_CLOSED = "📊 **{day} の2択アンケート**（受付終了・集計確定）"
MSG_POLL_MENTION_EVERYONE = "@everyone"
MSG_POLL_FOOTER = (
    "下のボタンで投票してね（初回 **+{pts} Pt**）\n"
    "途中の人数・％は投票後に自分だけ見えるよ。締め後にみんなへ公開されるよ"
)
MSG_POLL_OPEN_CHOICES = "**{option_a}**　／　**{option_b}**"
MSG_POLL_RESULTS_HEADING = "📈 **いまの途中結果**（自分だけに表示）"
MSG_POLL_EMPTY_VOTES = "まだ票がないよ"
# ラベルと棒を改行分離（ラベル長で棒の開始位置がズレない）
MSG_POLL_OPTION_LINE = "**{label}**\n{bar}　**{pct}%** · {count}人"
MSG_POLL_OPTION_LINE_EMPTY = "**{label}**"

MSG_BALANCE = (
    "💰 **いまの囲い隊ポイント**\n"
    "\n"
    "📅 月間獲得　**{monthly} Pt**\n"
    "⭐ 累計獲得　**{total} Pt**\n"
    "💳 残Pt　**{wallet} Pt**\n"
    "\n"
    "囲い隊ポイント交換所の特典は残Ptから使うよ。\n"
    "所持済みの付け替え・解除は Pt 不要。"
)

# パネルは Components V2（LayoutView）。文言とボタンを交互配置。詳細は各ボタン押下後
MSG_SHOP_HEADER = (
    "🏪 **囲い隊ポイント交換所**\n"
    "\n"
    "特典の支払いは **残Pt** だよ。\n"
    "ボタン色の目安： **緑＝無料**｜**青＝購入**｜**灰＝確認・一覧・作成**"
)
MSG_SHOP_SECTION_FREE = "■ 毎日1回無料！ポイントがもらえるよ"
MSG_SHOP_SECTION_EXCHANGE = (
    "■ 交換・変更したいボタンを押してね\n"
    "名前の色・肩書きは次の画面で値段が出るよ"
)
MSG_SHOP_SECTION_CARD = (
    "■ 自己紹介カード\n"
    "投稿は初回無料・作り直し **{regen} Pt**。シールは一覧で値段が出るよ"
)
MSG_SHOP_SECTION_PET = (
    "■ ガチャ\n"
    "おしーそペット **{pet_cost} Pt**/回　｜　みんなの作品 **{art_cost} Pt**/回\n"
    "ラインナップは毎月更新（待機から最大10枚）。更新時は雑談にお知らせするよ\n"
    "イラスト・写真は「作品を送る」から（採用で **+{accept} Pt**／投稿日あたり最大{accept_day}枚）"
)
MSG_SHOP_SECTION_GOODS = "■ グッズ（準備中）"
MSG_BTN_BALANCE = "残ポイント確認"
MSG_BTN_OMIKUJI = "おみくじ"
MSG_BTN_COLOR = "名前の色"
MSG_BTN_SHOULDER = "肩書き"
MSG_BTN_CARD = "カードを作る"
MSG_BTN_CARD_SEAL = "シール"
MSG_BTN_GOODS_SOON = "グッズ（準備中）"
MSG_BTN_PET_GACHA = "おしそペットガチャ（{price} Pt）"
MSG_BTN_PET_ALBUM = "おしそペット所持"
MSG_BTN_ART_GACHA = "みんなの作品ガチャ（{price} Pt）"
MSG_BTN_ART_ALBUM = "みんなの作品所持"
MSG_BTN_ART_SUBMIT = "作品を送る"
MSG_EMOJI_ART_SUBMIT = "🖌️"

MSG_EMOJI_BALANCE = "💰"
MSG_EMOJI_OMIKUJI = "🎋"
MSG_EMOJI_COLOR = "🎨"
MSG_EMOJI_SHOULDER = "🏷"
MSG_EMOJI_CARD = "🪪"
MSG_EMOJI_CARD_SEAL = "💮"
MSG_EMOJI_PET_GACHA = "🐾"
MSG_EMOJI_PET_ALBUM = "📷"
MSG_EMOJI_ART_GACHA = "🖼️"
MSG_EMOJI_ART_ALBUM = "🗂️"

MSG_ART_SUBMIT_MODAL_TITLE = "作品を送る"
MSG_ART_SUBMIT_FILE = "画像（1枚）または zip"
MSG_ART_SUBMIT_FILE_DESC = (
    "イラストや写真OK。1枚なら下のタイトルが付くよ。zip なら各ファイル名がタイトルになるよ"
)
MSG_ART_SUBMIT_TITLE = "タイトル"
MSG_ART_SUBMIT_TITLE_DESC = "1枚のとき必須。zip のときは使わないよ"
MSG_ART_SUBMIT_TITLE_PH = "作品のタイトル"
MSG_ART_SUBMIT_MODAL_ANON = "匿名にする"
MSG_ART_SUBMIT_MODAL_ANON_DESC = "オンだと公開も審査も名前を出さないよ（採用Pt・DMは本人へ届く）"
MSG_ART_SUBMIT_SENT_ANON = "公開： **匿名**"
MSG_ART_SUBMIT_SENT_NAMED = "公開： 名前あり"
MSG_ART_SUBMIT_EXCLUDED = "この機能はいま使えないみたい…"
MSG_ART_SUBMIT_COOLDOWN = "まだ少し間を空けてね。あと {left} でまた送れるよ"
MSG_ART_SUBMIT_NEED_FILE = "画像か zip を付けてね"
MSG_ART_SUBMIT_NEED_TITLE = "1枚のときはタイトルを書いてね"
MSG_ART_SUBMIT_BAD_FILE = (
    "うまく読み込めなかったみたい…画像か zip か確かめて、もう一度送ってね。\n"
    "直らないときは、このコードを管理者に教えてね。\n"
    "エラーコード: `FP-ART-SUBMIT-FILE-01`"
)
MSG_ART_SUBMIT_FAIL = (
    "うまくいかなかったみたい…ちょっと待って、もう一度試してみてね。\n"
    "直らないときは、このコードを管理者に教えてね。\n"
    "エラーコード: `{code}`"
)
MSG_ART_SUBMIT_SENT = (
    "作品を受け付けたよ。おしーその確認を待っててね。\n"
    "枚数： **{count}**\n"
    "{title_line}"
)
MSG_ART_SUBMIT_SENT_TITLE = "タイトル： **{title}**"
MSG_ART_SUBMIT_SENT_ZIP = "タイトル： 各ファイル名を使うよ"
MSG_ART_SUBMIT_STAFF = (
    "🖼️ **作品募集** `{id}`\n"
    "────────────────\n"
    "公開名：{sender}\n"
    "枚数：{count}\n"
    "{title_line}"
)
MSG_ART_SUBMIT_STAFF_TITLE = "タイトル：{title}"
MSG_ART_SUBMIT_STAFF_ZIP = "タイトル：各ファイル名"
MSG_ART_SUBMIT_STAFF_ZIP_BODY = (
    "🖼️ **作品募集** `{id}`\n"
    "────────────────\n"
    "公開名：{sender}\n"
    "枚数：{count}\n"
    "{claimer_line}"
    "タイトル\n"
    "{file_list}\n"
    "\n"
    "**いま見てる作品**（{index}/{count}）\n"
    "{current_icon}`{current}`"
)
MSG_ART_SUBMIT_ZIP_ICON_ACCEPTED = "✅ "
MSG_ART_SUBMIT_ZIP_ICON_REJECTED = "❌ "
MSG_ART_SUBMIT_ZIP_ICON_NONE = ""
MSG_ART_SUBMIT_STAFF_ACCEPTED = (
    "✅ **採用**\n"
    "🖼️ **作品募集** `{id}`\n"
    "────────────────\n"
    "公開名：{sender}\n"
    "対応者：{reviewer}\n"
    "待機ID：{ids}\n"
    "{skip_line}"
)
MSG_ART_SUBMIT_STAFF_ZIP_DONE = (
    "✅ **zip審査完了**\n"
    "🖼️ **作品募集** `{id}`\n"
    "────────────────\n"
    "公開名：{sender}\n"
    "対応者：{reviewer}\n"
    "採用：{accepted} 枚／却下：{rejected} 枚\n"
    "待機ID：{ids}\n"
    "{file_list}\n"
    "{skip_line}"
)
MSG_ART_SUBMIT_STAFF_SKIP = "取り込みスキップ：{skipped} 枚"
MSG_ART_SUBMIT_STAFF_REJECTED = (
    "❌ **却下**\n"
    "🖼️ **作品募集** `{id}`\n"
    "────────────────\n"
    "公開名：{sender}\n"
    "対応者：{reviewer}\n"
    "\n"
    "{reason_block}"
)
MSG_BTN_ART_SUBMIT_ACCEPT = "採用"
MSG_BTN_ART_SUBMIT_REJECT = "却下"
MSG_BTN_ART_SUBMIT_REJECT_CONFIRM = "却下を確定"
MSG_BTN_ART_SUBMIT_ZIP_PREV = "戻る"
MSG_BTN_ART_SUBMIT_ZIP_NEXT = "次へ"
MSG_ART_SUBMIT_ZIP_NEED_ALL = "まだ決めてない作品があるよ。全部採用か却下してね"
MSG_ART_SUBMIT_ZIP_REJECT_PICK = (
    "却下した作品があるよ。一括の却下理由を選んでね。\n"
    "「その他」なら内容を書いたあと、**却下を確定**を押してね"
)
MSG_ART_SUBMIT_ACCEPT_OK = "待機キューに入れたよ（{count} 枚）\n{dm_line}"
MSG_ART_SUBMIT_ACCEPT_DM_OK = "送信者へDMでお知らせしたよ"
MSG_ART_SUBMIT_ACCEPT_DM_FAIL = "送信者へDMできなかった（DM拒否の可能性）"
MSG_ART_SUBMIT_ACCEPT_DM = (
    "✅ **作品 採用**\n"
    "────────────────\n"
    "みんなの作品ガチャに送った作品、採用されたよ！\n"
    "待機キューに入ったから、ガチャに出るようになるよ。\n"
    "{pts_line}"
    "\n"
    "{subject_block}\n"
    "\n"
    "また送るときは、ショップの「作品を送る」から送ってね"
)
MSG_ART_SUBMIT_ACCEPT_DM_PTS = "囲い隊ポイント **+{pts} Pt** ゲットだよ\n"
MSG_GACHA_ANNOUNCE_POOL_PET = "おしそペットガチャ"
MSG_GACHA_ANNOUNCE_POOL_ART = "みんなの作品ガチャ"
MSG_GACHA_ANNOUNCE_MONTHLY = (
    "今月の {pool} に新しい子が {count} 枚入ったよ！\n"
    "{shop} のガチャから引いてみてね"
)
MSG_GACHA_ANNOUNCE_PROMOTE = (
    "{pool} に新しい子が {count} 枚追加されたよ（手動投入）\n"
    "{shop} のガチャから引いてみてね"
)
MSG_GACHA_ANNOUNCE_SHOP_FALLBACK = "囲い隊ポイント交換所"
MSG_ART_SUBMIT_ACCEPT_DM_SUBJECT = "🖼️ 送った作品"
MSG_ART_SUBMIT_ZIP_DM = (
    "🖼️ **作品 審査結果**\n"
    "────────────────\n"
    "みんなの作品ガチャに送った作品の審査が終わったよ。\n"
    "{pts_line}"
    "\n"
    "{sent_block}\n"
    "\n"
    "{accepted_block}\n"
    "\n"
    "{rejected_block}\n"
    "{reason_block}"
    "\n"
    "また送るときは、ショップの「作品を送る」から送ってね"
)
MSG_ART_SUBMIT_ZIP_DM_PTS = "\n囲い隊ポイント **+{pts} Pt** ゲットだよ（採用分）\n"
MSG_ART_SUBMIT_ZIP_DM_SENT = "🖼️ 送った作品"
MSG_ART_SUBMIT_ZIP_DM_ACCEPTED = "✅ 採用された作品"
MSG_ART_SUBMIT_ZIP_DM_REJECTED = "❌ 却下された作品"
MSG_ART_SUBMIT_ZIP_DM_NONE = "（なし）"
MSG_ART_SUBMIT_ZIP_DM_REASON = "■却下理由"
MSG_ART_SUBMIT_DM_OK = "送信者へDMでお知らせしたよ"
MSG_ART_SUBMIT_DM_FAIL = "送信者へDMできなかった（DM拒否の可能性）"
MSG_ART_SUBMIT_REJECT_PICK = (
    "却下理由を選んでね。\n"
    "「その他」なら内容を書いたあと、**却下を確定**を押してね"
)
MSG_ART_SUBMIT_REJECT_PICK_READY = "よければ **却下を確定** を押してね"
MSG_ART_SUBMIT_REJECT_DONE = "却下済みだよ。この画面の操作はもう使えないよ"
MSG_ART_SUBMIT_REJECT_SELECT_PH = "却下理由を選択"
MSG_ART_SUBMIT_REJECT_OTHER_TITLE = "却下理由（その他）"
MSG_ART_SUBMIT_REJECT_OTHER_LABEL = "理由"
MSG_ART_SUBMIT_REJECT_OTHER_PH = "却下理由を書いてね"
MSG_ART_SUBMIT_REJECT_OTHER_EMPTY = "理由を書いてね"
MSG_ART_SUBMIT_REJECT_NEED_REASON = "先に却下理由を選んでね"
MSG_ART_SUBMIT_REJECT_OK = "却下したよ\n{dm_line}"
MSG_ART_SUBMIT_REJECT_DM_OK = "送信者へDMで理由を送ったよ"
MSG_ART_SUBMIT_REJECT_DM_FAIL = "送信者へDMできなかった（DM拒否の可能性）"
MSG_ART_SUBMIT_REJECT_DM = (
    "❌ **作品 却下**\n"
    "────────────────\n"
    "みんなの作品ガチャに送った作品は、今回は採用できなかったよ。\n"
    "\n"
    "{subject_block}\n"
    "\n"
    "{reason_block}\n"
    "\n"
    "また送るときは、ショップの「作品を送る」から送ってね"
)
MSG_ART_SUBMIT_REJECT_DM_SUBJECT = "🖼️ 送った作品"
MSG_ART_SUBMIT_PERM = "採用・却下の権限がないよ"
MSG_ART_SUBMIT_GONE = "この投稿はもう処理済みか、見つからないよ"
MSG_ART_SUBMIT_BUSY = "いま {who} が審査中だよ。終わるか外れるまで待ってね（最長およそ15分）"
MSG_ART_SUBMIT_STAFF_CLAIMER = "担当：{who}"

MSG_PET_NET_NOTE = "回線速度によっては表示に時間がかかるよ。"
MSG_PET_GACHA_TIP = "いつでも交換所の「おしそペット所持」から見られるよ"
MSG_PET_GACHA_OK = (
    "🐾 **おしそペットガチャ**\n"
    "{title_line}"
    "\n"
    "ゲット！\n"
    "**−{price} Pt**　いまの残Pt **{total} Pt**\n"
    "\n"
    f"{MSG_PET_GACHA_TIP}"
)
MSG_PET_GACHA_TITLE = "**{label}**\n"
MSG_PET_GACHA_ID_ONLY = "`{label}`\n"
MSG_PET_GACHA_COMPLETE = "全部持ってるよ。更新まで待ってね。"
MSG_PET_GACHA_EMPTY = "更新まで待ってね。"
MSG_PET_GACHA_COOLDOWN = "ちょっと待ってね（あと約 {seconds} 秒）"
MSG_PET_GACHA_BUSY = "いま抽選中だよ。結果が出るまで待ってね"
MSG_PET_GACHA_ROLLING_1 = (
    "🐾 **おしそペットガチャ**\n"
    "\n"
    "抽選中…\n"
    f"{MSG_PET_NET_NOTE}"
)
MSG_PET_GACHA_ROLLING_2 = "🐾 **おしそペットガチャ**\n\n……！"
MSG_PET_GACHA_INSUFFICIENT = (
    "残Ptが足りないよ（必要 **{price} Pt**｜いま **{total} Pt**）"
)
MSG_PET_ALBUM_EMPTY = "まだおしーそペットを持っていないよ。ガチャでゲットしてね"
MSG_PET_ALBUM_CAPTION = (
    "📷 **おしそペット所持**\n"
    "ページ **{page}/{pages}**　全 **{total}** 枚（新しい順・最大{per_page}枚｜ページ）\n"
    "下の画像は **番号と同じ順** だよ\n"
    "\n"
    "{details}\n"
    "\n"
    f"{MSG_PET_NET_NOTE}"
)
MSG_PET_ALBUM_ITEM = "**{n}.** {title_line}\n　取得： {obtained}"
MSG_PET_ALBUM_ITEM_SAVE = "\n　保存期限： {until}"
MSG_PET_ALBUM_ITEM_SAVE_URGENT = "\n　**⚠ 保存期限： {until}（残りわずか）**"
MSG_PET_DM_SAVE = (
    "⚠ **保存期限** · 🐾 おしーそペット\n"
    "────────────────\n"
    "所持から、保存期限が切れる写真があるよ。\n"
    "\n"
    "対象： {label}\n"
    "保存期限： {until} まで（JST）\n"
    "\n"
    "必要なら、このメッセージに付いている画像を端末に保存してね。\n"
    "※ Discord のDMを閉じていると届かないことがあるよ。"
)
MSG_BTN_PET_FIRST = "先頭へ"
MSG_BTN_PET_PREV = "前へ"
MSG_BTN_PET_NEXT = "次へ"
MSG_BTN_PET_LAST = "最後へ"
MSG_PET_FILE_MISSING = (
    "画像ファイルが見つからないみたい…\n"
    "直らないときは、このコードを管理者に教えてね。\n"
    "エラーコード: `{code}`"
)
MSG_ART_AUTHOR_UNKNOWN = "不明なユーザー"
MSG_ART_AUTHOR_ANON = "匿名"
MSG_ART_FRAME_AUTHOR = "作者：{author}"
ADM_ART_VISIBILITY_ANON = "匿名"
ADM_ART_VISIBILITY_NAMED = "名前あり"
MSG_ART_NET_NOTE = "回線速度によっては表示に時間がかかるよ。"
MSG_ART_GACHA_TIP = "いつでも交換所の「みんなの作品所持」から見られるよ"
MSG_ART_GACHA_OK = (
    "🖼️ **みんなの作品ガチャ**\n"
    "\n"
    "{title_block}"
    "{author_block}"
    "ゲット！\n"
    "**−{price} Pt**　いまの残Pt **{total} Pt**\n"
    "\n"
    f"{MSG_ART_GACHA_TIP}"
)
MSG_ART_GACHA_TITLE = "**{label}**\n"
MSG_ART_GACHA_ID_ONLY = "`{label}`\n"
MSG_ART_GACHA_AUTHOR = "作者： **{author}**\n\n"
MSG_ART_GACHA_COMPLETE = "全部持ってるよ。更新まで待ってね。"
MSG_ART_GACHA_EMPTY = "更新まで待ってね。"
MSG_ART_GACHA_COOLDOWN = "ちょっと待ってね（あと約 {seconds} 秒）"
MSG_ART_GACHA_BUSY = "いま抽選中だよ。結果が出るまで待ってね"
MSG_ART_GACHA_ROLLING_1 = (
    "🖼️ **みんなの作品ガチャ**\n"
    "\n"
    "抽選中…\n"
    f"{MSG_ART_NET_NOTE}"
)
MSG_ART_GACHA_ROLLING_2 = "🖼️ **みんなの作品ガチャ**\n\n……！"
MSG_ART_GACHA_INSUFFICIENT = (
    "残Ptが足りないよ（必要 **{price} Pt**｜いま **{total} Pt**）"
)
MSG_ART_ALBUM_EMPTY = "まだ作品を持っていないよ。ガチャでゲットしてね"
MSG_ART_ALBUM_CAPTION = (
    "🗂️ **みんなの作品所持**\n"
    "ページ **{page}/{pages}**　全 **{total}** 枚（新しい順・最大{per_page}枚｜ページ）\n"
    "下の画像は **番号と同じ順** だよ\n"
    "\n"
    "{details}\n"
    "\n"
    f"{MSG_ART_NET_NOTE}"
)
MSG_ART_ALBUM_ITEM = "**{n}.** {title_line}\n　作者： {author}\n　取得： {obtained}"
MSG_ART_ALBUM_ITEM_SAVE = "\n　保存期限： {until}"
MSG_ART_ALBUM_ITEM_SAVE_URGENT = "\n　**⚠ 保存期限： {until}（残りわずか）**"
MSG_ART_DM_SAVE = (
    "⚠ **保存期限** · 🖼️ みんなの作品\n"
    "────────────────\n"
    "所持から、保存期限が切れる画像があるよ。\n"
    "\n"
    "対象： {label}\n"
    "作者： {author}\n"
    "保存期限： {until} まで（JST）\n"
    "\n"
    "必要なら、このメッセージに付いている画像を端末に保存してね。\n"
    "※ Discord のDMを閉じていると届かないことがあるよ。"
)
MSG_BTN_ART_FIRST = MSG_BTN_PET_FIRST
MSG_BTN_ART_PREV = MSG_BTN_PET_PREV
MSG_BTN_ART_NEXT = MSG_BTN_PET_NEXT
MSG_BTN_ART_LAST = MSG_BTN_PET_LAST
MSG_ART_FILE_MISSING = (
    "画像ファイルが見つからないみたい…\n"
    "直らないときは、このコードを管理者に教えてね。\n"
    "エラーコード: `{code}`"
)

MSG_COLOR_TITLE = "🎨 名前の色"
MSG_COLOR_DESC = (
    "メニューで色を選ぶと、**左の色帯**で実物の色が見えるよ。\n"
    "常設か **1週間** かを下のボタンで選んでね。\n"
    "\n"
    "はじめての色は残Ptで購入。\n"
    "持ってる色の付け替え・解除は **Pt なし**。\n"
    "1週間が満了すると所持から消え、可能なら直前の常設色に戻るよ。\n"
    "もう一度買うと、残っている期限の先から **さらに1週間** 延びるよ。\n"
    "\n"
    "💰 いまの残Pt　**{total} Pt**"
)
MSG_COLOR_EMBED_COLOR = 0x5865F2
MSG_COLOR_EMPTY = "まだ色が登録されてないよ。運営に追加してもらってね"
MSG_COLOR_SELECT_PLACEHOLDER = "色をプレビュー"
MSG_COLOR_LABEL_EQUIPPED = "{label}（装備中）"
MSG_COLOR_LABEL_OWNED = "{label}（所持済み）"
MSG_COLOR_LABEL_UNOWNED = "{label}（未所持）"
MSG_COLOR_LABEL_RENTAL = "{label}（1週間：{when}）"
MSG_COLOR_OPT_PRICE = "購入・常設 {price}｜1週間 {rental} Pt"  # Select説明（Markdown不可）
MSG_COLOR_OPT_SWAP = "所持済み・付け替えは無料"
MSG_COLOR_OPT_EXPIRES = "1週間所持中：{when}"
MSG_COLOR_PREVIEW_BUY_PERM = "👀 常設： **{label}**（未所持 → 購入 **{price} Pt**）\n左の色帯が、名前につく色だよ"
MSG_COLOR_PREVIEW_BUY_RENTAL = "⏳ 1週間： **{label}**（未所持 → 購入 **{price} Pt**）"
MSG_COLOR_PREVIEW_OWNED_PERM = "👀 常設： **{label}**（所持済み → 付け替え無料）"
MSG_COLOR_PREVIEW_OWNED_RENTAL = "⏳ 1週間： **{label}**（所持中・{when}）\n延長するなら下の「延長（有料）」を押してね"
MSG_COLOR_PREVIEW_RENTAL_BLOCKED = "⏳ 1週間： 常設を所持しているので不要だよ"
MSG_COLOR_BOUGHT = "🎨 **{label}** を装備したよ（**−{price} Pt**）\n残Pt： **{total} Pt**"
MSG_COLOR_EQUIPPED = "🎨 **{label}** に付け替えたよ"
MSG_COLOR_UNEQUIPPED = "色を外したよ"
MSG_COLOR_INSUFFICIENT = "残Ptが足りないよ（必要 **{price} Pt**｜いま **{total} Pt**）"
MSG_COLOR_NOT_FOUND = "その色はショップにないみたい"
MSG_COLOR_NEED_PREVIEW = "先にメニューで色を選んでね"
MSG_COLOR_ROLE_FAIL = (
    "色の付け替えができなかったみたい…\n"
    "直らないときは、このコードを管理者に教えてね。\n"
    "エラーコード: `{code}`"
)
MSG_BTN_COLOR_CONFIRM_IDLE = "色を選んでね"
MSG_BTN_COLOR_BUY_PERM = "購入・常設 {price} Pt"
MSG_BTN_COLOR_EQUIP_PERM = "無料で付け替え"
MSG_BTN_COLOR_BUY_RENTAL = "購入・1週間 {price} Pt"
MSG_BTN_COLOR_EQUIP_RENTAL = "無料で付け替え（1週間）"
MSG_BTN_COLOR_EXTEND_RENTAL = "延長・1週間 {price} Pt"
MSG_BTN_COLOR_RENTAL_BLOCKED = "常設所持中"
MSG_COLOR_RENTAL_BLOCKED = "この色は常設を持っているよ。1週間は買えないよ"
MSG_BTN_COLOR_UNEQUIP = "色を外す"

MSG_SHOULDER_TITLE = "🏷 肩書き"
MSG_SHOULDER_DESC = (
    "メニューで選んで、常設か **1週間** かを下のボタンで決めてね。\n"
    "Discord のロールとして表示されるよ（名前の色とは別スロット）\n"
    "\n"
    "はじめての肩書きは残Ptで購入。\n"
    "持ってる付け替え・解除は **Pt なし**。\n"
    "常設・1週間あわせて装備は **1つ**。満了で可能なら常設に戻るよ。\n"
    "もう一度買うと、残っている期限の先から **さらに1週間** 延びるよ。\n"
    "\n"
    "💰 いまの残Pt　**{total} Pt**"
)
MSG_SHOULDER_EMBED_COLOR = 0xEB459E
MSG_SHOULDER_EMPTY = "まだ肩書きが登録されてないよ。運営に追加してもらってね"
MSG_SHOULDER_SELECT_PLACEHOLDER = "肩書きを選ぶ"
MSG_SHOULDER_LABEL_EQUIPPED = "{label}（装備中）"
MSG_SHOULDER_LABEL_OWNED = "{label}（所持済み）"
MSG_SHOULDER_LABEL_UNOWNED = "{label}（未所持）"
MSG_SHOULDER_LABEL_RENTAL = "{label}（1週間：{when}）"
MSG_SHOULDER_OPT_PRICE = "購入・常設 {price}｜1週間 {rental} Pt"  # Select説明（Markdown不可）
MSG_SHOULDER_OPT_SWAP = "所持済み・付け替えは無料"
MSG_SHOULDER_OPT_EXPIRES = "1週間所持中：{when}"
MSG_SHOULDER_PREVIEW_BUY_PERM = "👀 常設： **{label}**（未所持 → 購入 **{price} Pt**）"
MSG_SHOULDER_PREVIEW_BUY_RENTAL = "⏳ 1週間： **{label}**（未所持 → 購入 **{price} Pt**）"
MSG_SHOULDER_PREVIEW_OWNED_PERM = "👀 常設： **{label}**（所持済み → 付け替え無料）"
MSG_SHOULDER_PREVIEW_OWNED_RENTAL = "⏳ 1週間： **{label}**（所持中・{when}）\n延長するなら下の「延長（有料）」を押してね"
MSG_SHOULDER_PREVIEW_RENTAL_BLOCKED = "⏳ 1週間： 常設を所持しているので不要だよ"
MSG_SHOULDER_BOUGHT = "🏷 **{label}** を装備したよ（**−{price} Pt**）\n残Pt： **{total} Pt**"
MSG_SHOULDER_EQUIPPED = "🏷 **{label}** に付け替えたよ"
MSG_SHOULDER_UNEQUIPPED = "肩書きを外したよ"
MSG_SHOULDER_INSUFFICIENT = "残Ptが足りないよ（必要 **{price} Pt**｜いま **{total} Pt**）"
MSG_SHOULDER_NOT_FOUND = "その肩書きはショップにないみたい"
MSG_SHOULDER_NEED_PREVIEW = "先にメニューで肩書きを選んでね"
MSG_SHOULDER_ROLE_FAIL = (
    "肩書きの付け替えができなかったみたい…\n"
    "直らないときは、このコードを管理者に教えてね。\n"
    "エラーコード: `{code}`"
)
MSG_BTN_SHOULDER_CONFIRM_IDLE = "肩書きを選んでね"
MSG_BTN_SHOULDER_BUY_PERM = "購入・常設 {price} Pt"
MSG_BTN_SHOULDER_EQUIP_PERM = "無料で付け替え"
MSG_BTN_SHOULDER_BUY_RENTAL = "購入・1週間 {price} Pt"
MSG_BTN_SHOULDER_EQUIP_RENTAL = "無料で付け替え（1週間）"
MSG_BTN_SHOULDER_EXTEND_RENTAL = "延長・1週間 {price} Pt"
MSG_BTN_SHOULDER_RENTAL_BLOCKED = "常設所持中"
MSG_SHOULDER_RENTAL_BLOCKED = "この肩書きは常設を持っているよ。1週間は買えないよ"
MSG_BTN_SHOULDER_UNEQUIP = "肩書きを外す"

MSG_ERR_GENERIC = (
    "うまくいかなかったみたい…ちょっと待って、もう一度試してみてね。\n"
    "直らないときは、このコードを管理者に教えてね。\n"
    "エラーコード: `{code}`"
)
MSG_FEATURE_OFF = "いまはこの機能がオフになってるよ"
MSG_EXCLUDED = "この機能は使えない設定になってるよ"
MSG_ALBUM_NOT_YOURS = "これは自分の所持一覧だけ操作できるよ"

MSG_CARD_EDITOR = (
    "🪪 **プロフィールカード**\n"
    "背景・枠・シール・肩書きを選んで、プロフィールを書いてね。\n"
    "投稿は初回無料｜再投稿 **{price} Pt**"
    "（好きなゲーム／活動時間／ひとこと 各最大 {max_field} 文字）"
)
MSG_CARD_BG_PLACEHOLDER = "背景を選ぶ"
MSG_CARD_FRAME_PLACEHOLDER = "枠を選ぶ"
MSG_CARD_SEAL_PLACEHOLDER = "シールを選ぶ（最大5・未選択＝なし）"
MSG_CARD_SHOULDER_PLACEHOLDER = "肩書きチップを選ぶ（最大3・未選択＝なし）"
MSG_CARD_SEAL_PLACEHOLDER_EMPTY = "所持シールがまだないよ"
MSG_CARD_SHOULDER_PLACEHOLDER_EMPTY = "所持肩書きがまだないよ"
MSG_CARD_SEAL_EMPTY_OPT = "（シールなし）"
MSG_CARD_SHOULDER_EMPTY_OPT = "（肩書きなし）"
MSG_CARD_BTN_INTRO = "プロフィールを書く"
MSG_CARD_BTN_BUY_SEAL = "シールを買う"
MSG_CARD_BTN_BUY_SHOULDER = "肩書きを買う"
MSG_CARD_BTN_BACK = "カードに戻る"
MSG_CARD_BTN_POST = "自己紹介チャンネルに投稿"
MSG_CARD_MODAL_TITLE = "プロフィール"
MSG_CARD_MODAL_GAMES_LABEL = "好きなゲーム（最大{max}文字）"
MSG_CARD_MODAL_GAMES_PH = "例）原神・VALORANT"
MSG_CARD_MODAL_ACTIVITY_LABEL = "活動時間（最大{max}文字）"
MSG_CARD_MODAL_ACTIVITY_PH = "例）平日夜／休日ひる"
MSG_CARD_MODAL_BLURB_LABEL = "ひとこと（最大{max}文字）"
MSG_CARD_MODAL_BLURB_PH = "例）気軽に誘ってね"
MSG_CARD_LABEL_GAMES = "好きなゲーム"
MSG_CARD_LABEL_ACTIVITY = "活動時間"
MSG_CARD_LABEL_BLURB = "ひとこと"
MSG_CARD_BUY_SEAL_HINT = (
    "💮 **シール購入**\n"
    "メニューで見た目をプレビューして、「このシールを買う」で確定してね。\n"
    "👀 **{label}**{category_bit}\n"
    "購入 **{price} Pt**｜残Pt **{total} Pt**"
)
MSG_CARD_BUY_SEAL_PLACEHOLDER = "シールをプレビュー"
MSG_CARD_BTN_SEAL_CONFIRM = "このシールを買う"
MSG_CARD_SEAL_NEED_PREVIEW = "先にメニューでシールを選んでね"
MSG_CARD_SEAL_ALL_OWNED = "いま買えるシールは全部持ってるよ"
MSG_CARD_SEAL_OWNED = "そのシールはもう持ってるよ"
MSG_CARD_SEAL_GIFT_ONLY = "そのシールはショップでは買えないよ（プレゼント専用）"
MSG_CARD_SEAL_BOUGHT = "💮 **「{label}」** をゲット！（**−{price} Pt**）"
MSG_CARD_SEAL_PREVIEW_FAIL = (
    "うまくプレビューできなかったみたい…もう一度選んでね。\n"
    "直らないときは、このコードを管理者に教えてね。\n"
    "エラーコード: `FP-SEAL-PREV-01`"
)
MSG_CARD_NO_PTS = "残Ptが足りないみたい…"
MSG_CARD_NO_CHANNEL = (
    "自己紹介チャンネルがまだ設定されてないみたい。管理者に聞いてね。\n"
    "エラーコード: `FP-CARD-CH-01`"
)
MSG_CARD_POST = "{mention} のプロフィールカードだよ"
MSG_CARD_POST_OK = "自己紹介チャンネルに投稿したよ"

ADM_SEAL_ADD_OK = "シールを {count} 件追加したよ（ID: {ids}）"
ADM_SEAL_ADD_PARTIAL = (
    "シールを {count} 件追加したよ（スキップ {skipped}｜ID: {ids}）"
)
ADM_SEAL_ADD_NONE = "失敗 — 追加できる画像がなかった（`FP-SEAL-ADD-01`）"
ADM_SEAL_GIFT_OK = "付与したよ — シール「{label}」（`{id}`）→ {user}"
ADM_SEAL_GIFT_OWNED = "失敗 — もう持ってる（{user} / `{id}`）"
ADM_SEAL_GIFT_NOT_FOUND = "失敗 — シールが見つからない（`{id}`｜FP-SEAL-GIFT-01）"
ADM_SEAL_TAKE_OK = "回収したよ — シール「{label}」（`{id}`）← {user}"
ADM_SEAL_TAKE_NOT_OWNED = "失敗 — 持ってない（{user} / `{id}`）"
ADM_SEAL_TAKE_NOT_FOUND = "失敗 — シールが見つからない（`{id}`｜FP-SEAL-TAKE-01）"

ADM_SEAL_EDIT_OK = "シールを更新したよ（`{id}`｜{label}｜**{price} Pt**｜{gift}）"
ADM_SEAL_EDIT_NOT_FOUND = "失敗 — シールが見つからない（`{id}`｜FP-SEAL-EDIT-01）"
ADM_SEAL_REMOVE_OK = "シールを削除したよ（`{id}`｜所持掃除 {users} 人）"
ADM_SEAL_REMOVE_NOT_FOUND = "失敗 — シールが見つからない（`{id}`｜FP-SEAL-REMOVE-01）"
ADM_SEAL_GIFT_FLAG_ON = "付与専用"
ADM_SEAL_GIFT_FLAG_OFF = "購入可"
ADM_PET_TAKE_OK = (
    "回収したよ — ペット `{id}` ← {user}\nプール上のペットはそのまま残してある"
)
ADM_PET_TAKE_NOT_OWNED = "失敗 — 持ってない（{user} / `{id}`）"
ADM_ART_TAKE_OK = (
    "回収したよ — 作品 `{id}` ← {user}\nプール上の作品はそのまま残してある"
)
ADM_ART_TAKE_NOT_OWNED = "失敗 — 持ってない（{user} / `{id}`）"
ADM_DEBUG_DISABLED = (
    "失敗 — 開発用コマンドはいまオフだよ。"
    "`HUB_ALLOW_DEBUG=1` が必要（`FP-DEBUG-01`）"
)
ADM_DEBUG_GRANT_ALL_OK = (
    "{user} に所持をまとめて付けたよ\n"
    "月間 **{monthly}** ｜ 累計獲得 **{total}** ｜ 残 **{wallet}**\n"
    "シール +{seals_added}（所持 {seals_total}）\n"
    "ペット +{pets_added}（所持 {pets_total}）\n"
    "作品 +{arts_added}（所持 {arts_total}）\n"
    "色 +{colors_added}（所持 {colors_total}）\n"
    "肩書き +{shoulders_added}（所持 {shoulders_total}）\n"
    "カード： {card}"
)
ADM_DEBUG_GRANT_CARD_ON = "作成済みに更新"
ADM_DEBUG_GRANT_CARD_SKIP = "変更なし"

MSG_RANK_TITLE_MONTHLY = "📅 月間Pt獲得ランキング"
MSG_RANK_TITLE_TOTAL = "⭐ 累計Pt獲得ランキング"
MSG_RANK_HEAD_MONTHLY = "今月（{month_ja}）の獲得 Top10"
MSG_RANK_HEAD_TOTAL = "はじめてからの獲得合計 Top10"
MSG_RANK_EMPTY = "まだランクインしている人はいないよ"
MSG_RANK_FOOTER = "上位10人・0点は非表示　｜　自分の順位は下のボタン"
MSG_RANK_ROW = "{medal} **{rank}位**　{name}\n　　**{pts} Pt**"
MSG_RANK_ME = (
    "🏅 **あなたの順位**\n"
    "\n"
    "📅 月間Pt獲得　**{monthly_rank}**　**{monthly} Pt**\n"
    "⭐ 累計Pt獲得　**{total_rank}**　**{total} Pt**"
)
MSG_RANK_ME_RANK = "{rank}位"
MSG_RANK_ME_OUT = "圏外"
MSG_BTN_RANK_ME = "自分の順位"
MSG_BTN_RANK_MONTHLY = "月間Pt獲得"
MSG_BTN_RANK_TOTAL = "累計Pt獲得"
MSG_BTN_RANK_MONTHLY_ON = "月間Pt獲得 ✓"
MSG_BTN_RANK_TOTAL_ON = "累計Pt獲得 ✓"
MSG_EMOJI_RANK_ME = "🏅"
MSG_EMOJI_RANK_MONTHLY = "📅"
MSG_EMOJI_RANK_TOTAL = "⭐"
MSG_RANK_COLOR_MONTHLY = 0x57F287
MSG_RANK_COLOR_TOTAL = 0xFEE75C
MSG_HISTORY_TITLE = "📜 {month_ja} の囲い隊ポイント（確定）"
MSG_HISTORY_DESC = "{month_ja} の月間 Top10 だよ。おつかれさま！"

# --- 管理者向け（事実先出し・口調は同僚への短文） ---
ADM_OK = "できたよ — {detail}"
ADM_FAIL = "失敗 — {detail}（{code}）"
ADM_SHOW = (
    "確認 — {user}\n"
    "\n"
    "**ポイント**\n"
    "月間獲得 **{monthly} Pt**\n"
    "累計獲得 **{total} Pt**\n"
    "残Pt **{wallet} Pt**\n"
    "\n"
    "**所持・装備**\n"
    "色　　　装備 **{color_eq}** ｜ 所持 {colors_n}\n"
    "肩書き　装備 **{shoulder_eq}** ｜ 所持 {shoulders_n}\n"
    "ペット　所持 {pets_n}\n"
    "作品　　所持 {arts_n}\n"
    "シール　所持 {seals_n}{seals_detail}\n"
    "カード　{card}\n"
    "\n"
    "{daily}"
)
ADM_SHOW_SEALS_DETAIL = "\n　　　　（{labels}）"
ADM_SHOW_CARD_YES = "作成済み"
ADM_SHOW_CARD_NO = "未作成"
ADM_SHOW_NONE = "なし"
ADM_SHOW_MODE_PERM = "常設"
ADM_SHOW_MODE_RENTAL = "1週間"
ADM_SHOW_EQUIP = "{label}（{mode}）"
ADM_SHOW_DAILY = (
    "**日次**（{day}）\n"
    "{rows}\n"
    "おみくじ　{omikuji}\n"
    "おしーそへ送る　冷却 {question_cd}"
)
ADM_SHOW_DAILY_ROW = "{label}　{used}/{maxw}（残 {left}）"
ADM_SHOW_OMIKUJI_OPEN = "まだ引ける"
ADM_SHOW_OMIKUJI_DONE = "済み（{rank}｜**{pts} Pt**）"
ADM_SHOW_QUESTION_CD_OPEN = "なし（送れる）"
ADM_SHOW_QUESTION_CD_LEFT = "あと {h}時間{m}分{s}秒"
ADM_SHOW_QUESTION_CD_LEFT_MS = "あと {m}分{s}秒"
ADM_SHOW_QUESTION_CD_LEFT_S = "あと {s}秒"



ADM_RESET_USER_OK = (
    "{user} をリセットしたよ（範囲： {scope}"
    "{extra}）"
)
ADM_RESET_ALL_OK = (
    "全体リセットしたよ（対象 {users} 人｜範囲： {scope}"
    "{extra}）"
)
ADM_RESET_PART_MONTHLY = "今月Pt"
ADM_RESET_PART_TOTAL = "累計獲得・残Pt"
ADM_RESET_PART_PETS = "ペット"
ADM_RESET_PART_ARTS = "作品"
ADM_RESET_PART_SEALS = "シール"
ADM_RESET_PART_CARD = "カード"
ADM_RESET_PART_COLORS = "色"
ADM_RESET_PART_SHOULDERS = "肩書き"
ADM_RESET_PART_OMIKUJI = "おみくじ当日"
ADM_RESET_PART_DAILY = "日次キャップ"
ADM_RESET_PART_GACHA_CD = "ガチャ冷却"
ADM_RESET_PART_QUESTION_CD = "質問箱冷却"
ADM_RESET_PARTS = "｜消した： {parts}"
ADM_RESET_ROLE_WARN = "｜ロールを外せなかった人がいる（要確認）"
ADM_PURGE_DRY = (
    "確認（dry_run）: スコープ `{scope}`\n"
    "{detail}\n"
    "消すときは dry_run=false かつ confirm=true で再実行してね（復旧不可）"
)
ADM_PURGE_OK = (
    "完了： スコープ `{scope}` を削除したよ（復旧不可）\n"
    "{detail}"
)
ADM_PURGE_NEED_CONFIRM = (
    "失敗： 実行するには dry_run=false かつ confirm=true が必要だよ\n"
    "エラーコード: `FP-PURGE-02`"
)
ADM_DEBUG_CLEAR_OMIKUJI = "おみくじ当日分を消したよ — {user}（また引ける）"
ADM_DEBUG_CLEAR_DAILY = "日次キャップをクリアしたよ — {user}"
ADM_DEBUG_CLEAR_GACHA_CD = "ガチャ冷却を解除したよ — {user}"
ADM_DEBUG_CLEAR_ART_GACHA_CD = "作品ガチャ冷却を解除したよ — {user}"
ADM_DEBUG_CLEAR_QUESTION_CD = "質問箱の再送冷却を解除したよ — {user}"
ADM_DEBUG_CLEAR_QUESTION_FREE = (
    "旧・質問初回無料フラグを消したよ — {user}（現行は毎回課金。冷却は別）"
)
ADM_DEBUG_GRANT_BALANCE_OK = (
    "残Ptを更新したよ — {user}\n"
    "操作： {mode}｜前 {before} → 後 {after}（差分 {delta}）"
)
ADM_DEBUG_SEED_RANK_OK = (
    "ランキング用シードを入れたよ\n"
    "人数 {count}（実在 {real}｜仮想 {virtual}）\n"
    "月間上限 {monthly_max}｜累計上限 {total_max}\n"
    "消すときは `/fanpoint debug clear-seed`"
)
ADM_DEBUG_CLEAR_SEED_OK = (
    "シードを消したよ（対象 {cleared}｜復元 {restored}｜仮想削除 {removed_virtual}）"
)
ADM_DEBUG_CLEAR_SEED_EMPTY = "消すシードはないよ"
ADM_EXPLAIN_USER = (
    "内訳 — ユーザー `{user_id}`\n"
    "\n"
    "**ポイント**\n"
    "月間獲得 **{monthly} Pt**｜累計獲得 **{total} Pt**｜残Pt **{wallet} Pt**\n"
    "次回質問コスト目安 **{q_next_cost} Pt**\n"
    "\n"
    "{daily}\n"
    "\n"
    "**ガチャ冷却（メモリ）**\n"
    "ペット　{pet_cd}\n"
    "作品　　{art_cd}"
)
ADM_EXPLAIN_CD_NONE = "なし"
ADM_EXPLAIN_CD_HMS = "あと {h}時間{m}分{s}秒"
ADM_EXPLAIN_CD_MS = "あと {m}分{s}秒"
ADM_EXPLAIN_CD_S = "あと {s}秒"
ADM_EXPLAIN_MSG_OUT = "対象外CH（加点なし）"
ADM_EXPLAIN_MSG_BUILDCARD = "buildcard CH（加点なし・先付けなし）"
ADM_EXPLAIN_MSG_NOTIFY = (
    "notify CH — 投稿加点なし。リアクション送信 +{send}（投稿から {secs} 秒以内）"
)
ADM_EXPLAIN_MSG_BOT = "Bot 投稿（notify 以外は加点なし）"
ADM_EXPLAIN_MSG_EMPTY = "本文・添付なし（スタンプのみ含む）→ 加点なし"
ADM_EXPLAIN_MSG_EXCLUDED = "除外ロール｜Bot扱い — kind={kind} でも投稿加点なし（先付けは種別による）"
ADM_EXPLAIN_MSG_CAP = "上限到達 — kind={kind}（{used}/{cap}）→ 今回 0 Pt"
ADM_EXPLAIN_MSG_OK = (
    "加点見込み — kind={kind} +{gain} Pt（消化後 {used}+{gain}/{cap}・残枠想定 {left}）"
)
ADM_EXPLAIN_MSG_OK_REACT = (
    "加点見込み — kind={kind} 投稿 +{gain} Pt（{used}/{cap}→残 {left}）\n"
    "リアクション： 受信 +{recv}｜送信 +{send}（自分リアクションは無効）"
)
ADM_EXPLAIN_MSG_GQ_PARENT = "gquestion 親CH本文は対象外（スレ内のみ）"
ADM_EXPLAIN_MSG_GQ = (
    "gquestion スレ — 先頭 +{thread_gain}（日 {thread_used}/{thread_cap}）｜"
    "他人返信 +{reply_gain}（このスレ {reply_used}/{reply_cap}・作成者追記は除く）"
)
ADM_EXPLAIN_MSG_UNKNOWN = "未対応 kind={kind}"
ADM_EXPLAIN_NEED_TARGET = (
    "失敗 — `user` か `message_id` のどちらかを指定してね（`FP-DEBUG-EXPLAIN-01`）"
)
ADM_EXPLAIN_MSG_HEADER = "メッセージ加点判定 — `{message_id}`（kind={kind}）\n{detail_block}"
ADM_EXPLAIN_MSG_FETCH_FAIL = (
    "失敗 — メッセージを取得できなかった（チャンネルを指定するか ID を確認）（`FP-DEBUG-EXPLAIN-02`）"
)
ADM_PING_OK = "pong — ゲートウェイ遅延 約 {latency_ms} ms"
ADM_POLL_CLOSED = "アンケートを締めたよ（day={day}）"
ADM_POLL_CLOSE_NONE = "失敗 — 締められる進行中アンケートがない（`FP-POLL-CLOSE-02`）"
ADM_QUESTION_LIST = "質問一覧（{status_label}・{count} 件）\n{preview_block}"
ADM_QUESTION_LIST_EMPTY = "該当する質問はないよ（{status_label}）"
ADM_QUESTION_SHOW_NOT_FOUND = "失敗 — 質問 `{id}` が見つからない（`FP-Q-GONE-01`）"

ADM_POLL_ADDED = "プールに追加したよ。残り {count} 件"
ADM_POLL_IMPORT_OK = "完了: アンケートを {added} 件追加した。プール残り {count} 件"
ADM_POLL_IMPORT_DRY = (
    "確認のみ（未追加）: 有効 {added} 件。先頭:\n{preview_block}\n"
    "投入するときは `dry_run=false`"
)
ADM_POLL_IMPORT_FAIL = "失敗: {detail}（`{code}`）"
ADM_POLL_EMPTY = (
    "失敗 — プールが空で投稿できない。"
    "先に `/fanpoint poll add` または `poll import` してね（`FP-POLL-EMPTY-01`）"
)
ADM_POLL_POSTED = "投稿したよ。プール残り {count} 件"
ADM_POLL_LIST = (
    "プール残り {count} 件（出題はランダム。No は next 用）"
    "ページ {page}/{pages}\n"
    "次に予約: {next_line}\n"
    "{preview_block}"
)
ADM_POLL_NEXT_OK = "完了: No.{no} を次出題に予約した — {question}"
ADM_POLL_NEXT_FAIL = (
    "失敗 — No.{no} はない（プール {count} 件）（`{code}`）"
)
ADM_PET_LIST_EMPTY = "{scope}のペットはいま 0 件だよ"
ADM_PET_LIST_CAPTION = (
    "ペット（{scope}）ページ {page}/{pages}｜全 {total} 件\n"
    "選択： ID `{id}` / {label}\n"
    "状態： {state}\n"
    "ファイル： `{file}`\n"
    "{extra}"
)
ADM_PET_LIST_SELECT_PH = "一覧から選ぶ"
ADM_PET_BTN_DELETE = "削除"
ADM_PET_BTN_RENAME = "表示名を変更"
ADM_PET_BTN_CONFIRM_DELETE = "本当に削除する"
ADM_PET_RENAME_TITLE = "表示名を変更"
ADM_PET_RENAME_LABEL = "表示名（空で #ID）"
ADM_PET_RENAME_PH = "表示名（空なら #ID）"
ADM_PET_SCOPE_GACHA = "ガチャ側"
ADM_PET_SCOPE_WAITING = "待機"
ADM_PET_STATE_GACHA = "排出中"
ADM_PET_STATE_WAITING = "待機"
ADM_PET_STATE_SAVE = "排出停止・保存期限： {until}"
ADM_PET_SHOW = (
    "ペット詳細\n"
    "ID `{id}` / {label}\n"
    "状態： {state}\n"
    "ファイル： `{file}`\n"
    "待機登録： {queued}\n"
    "ガチャ投入： {promoted}\n"
    "保存期限： {save_until}\n"
    "所持者： {owners} 人"
)
ADM_PET_NOT_FOUND = "失敗 — ペット `{id}` が見つからない（`FP-PET-01`）"
ADM_PET_SCAN = (
    "スキャンしたよ。"
    "新規取り込み {count} 件｜ガチャ側 {pool} 件"
)
ADM_PET_ADD_OK = (
    "待機へ {count} 枚入れたよ（待機合計 {waiting}｜ID: {ids}）"
)
ADM_PET_ADD_PARTIAL = (
    "待機へ {count} 枚入れたよ"
    "（スキップ {skipped}｜待機合計 {waiting}｜ID: {ids}）"
)
ADM_PET_ADD_NONE = "失敗 — 追加できる画像がなかった（`FP-PET-ADD-01`）"
ADM_PET_PROMOTE_OK = (
    "待機から {promoted} 枚をガチャへ入れたよ。"
    "{retire_part}"
    "今月の残枠は {remaining} 枚。"
)
ADM_PET_PROMOTE_RETIRE = (
    "古い {retired} 枚は排出停止にした。保存期限は {until} まで。"
)
ADM_PET_PROMOTE_EMPTY = "失敗 — 待機が空だよ（`FP-PET-PROMOTE-01`）"
ADM_PET_PROMOTE_QUOTA = (
    "失敗 — 今月の投入枠がもうない。"
    "来月になるか、枠の設定を確認してね（`FP-PET-PROMOTE-02`）"
)
ADM_PET_RETIRE_OK = (
    "`{id}` を排出停止にしたよ。"
    "保存期限は {until} まで。所持者 {owners} 人"
)
ADM_PET_RETIRE_DELETED = "`{id}` を削除したよ（所持者0）"
ADM_PET_RETIRE_ALREADY = (
    "`{id}` はすでに保存期限付きだよ（期限 {until}）"
)
ADM_PET_DELETE_OK = "`{id}` を削除したよ"
ADM_PET_DELETE_SAVE = (
    "`{id}` を排出停止にしたよ。"
    "保存期限は {until} まで。所持者 {owners} 人"
)
ADM_PET_DELETE_NEED_FORCE = (
    "失敗 — 所持者あり｜保存期限中。"
    "即削除するなら force: true（`FP-PET-DELETE-01`）\n"
    "ID `{id}` 所持者 {owners} 人｜期限 {until}"
)
ADM_PET_STATS = (
    "ペットのいま\n"
    "ガチャ側 {gacha}｜待機 {waiting}｜保存期限中 {save_until}\n"
    "今月の投入（{month}）{used}/{max}（残 {remaining}）\n"
    "DM失敗ログ： {dm_fail} 件"
)
ADM_PET_RENAME_OK = "`{id}` の表示名を {label} にしたよ"
ADM_PET_SIM_DRY = (
    "dry-run（月初相当の予告）\n"
    "待機 {waiting} 枚｜今月残枠 {remaining} 枚 → 投入予定 {will} 枚\n"
    "本番は dry_run: false"
)
ADM_PET_SIM_OK = "月初相当を実行したよ\n{detail_block}"
ADM_ART_LIST_EMPTY = "{scope}の作品はいま 0 件だよ"
ADM_ART_LIST_SELECT_PH = ADM_PET_LIST_SELECT_PH
ADM_ART_LIST_CAPTION = (
    "作品（{scope}）ページ {page}/{pages}｜全 {total} 件\n"
    "選択： ID `{id}` / {label}\n"
    "作者： {author}\n"
    "公開： {visibility}\n"
    "状態： {state}\n"
    "ファイル： `{file}`\n"
    "{extra}"
)
ADM_ART_BTN_DELETE = ADM_PET_BTN_DELETE
ADM_ART_BTN_RENAME = "タイトルを変更"
ADM_ART_BTN_CONFIRM_DELETE = ADM_PET_BTN_CONFIRM_DELETE
ADM_ART_RENAME_TITLE = "タイトルを変更"
ADM_ART_RENAME_LABEL = "タイトル（空で #ID）"
ADM_ART_RENAME_PH = "タイトル（空なら #ID）"
ADM_ART_SCOPE_GACHA = "ガチャ側"
ADM_ART_SCOPE_WAITING = "待機"
ADM_ART_STATE_GACHA = "排出中"
ADM_ART_STATE_WAITING = "待機"
ADM_ART_STATE_SAVE = "排出停止・保存期限： {until}"
ADM_ART_SHOW = (
    "作品詳細\n"
    "ID `{id}` / {label}\n"
    "作者： {author}\n"
    "作者ID： `{author_id}`\n"
    "公開： {visibility}\n"
    "状態： {state}\n"
    "ファイル： `{file}`\n"
    "待機登録： {queued}\n"
    "ガチャ投入： {promoted}\n"
    "保存期限： {save_until}\n"
    "所持者： {owners} 人"
)
ADM_ART_NOT_FOUND = "失敗 — 作品 `{id}` が見つからない（`FP-ART-01`）"
ADM_ART_SCAN = (
    "スキャンしたよ。"
    "直置き未取り込み {orphans} 件｜ガチャ側 {pool} 件\n"
    "作品は作者が必要なので、未取り込み分は `/fanpoint art add` で入れ直してね"
)
ADM_ART_ADD_OK = (
    "待機へ {count} 枚入れたよ（作者： {author}｜公開： {visibility}｜待機合計 {waiting}｜ID: {ids}）"
)
ADM_ART_ADD_PARTIAL = (
    "待機へ {count} 枚入れたよ"
    "（作者： {author}｜公開： {visibility}｜スキップ {skipped}｜待機合計 {waiting}｜ID: {ids}）"
)
ADM_ART_ADD_NONE = "失敗 — 追加できる画像がなかった。作品は user 指定が必要（`FP-ART-ADD-01`）"
ADM_ART_ADD_NEED_USER = "失敗 — 作者 user を指定してね（`FP-ART-ADD-03`）"
ADM_ART_SUBMIT_SHOW_NOT_FOUND = "失敗 — 作品募集 `{id}` が見つからない（`FP-ART-SUBMIT-GONE-01`）"
ADM_ART_SUBMIT_SHOW_DENIED = "失敗 — 作品募集の照会権限がない（`FP-ART-SUBMIT-PERM-01`）"
ADM_ART_SUBMIT_SHOW = (
    "作品募集 `{id}`\n"
    "状態： {status}\n"
    "送信者： {sender}\n"
    "送信者ID： `{sender_id}`\n"
    "公開： {visibility}\n"
    "枚数： {count}\n"
    "タイトル： {title}\n"
    "ファイル： {files}\n"
    "受付： {created}\n"
    "審査： {reviewed}\n"
    "対応者： {reviewer}\n"
    "{reason_part}"
    "採用アートID： {art_ids}\n"
    "審査メッセージID： {staff_message_id}"
)
ADM_ART_EDIT_OK = "作品を更新したよ（`{id}`｜{label}｜作者： {author}｜公開： {visibility}）"
ADM_ART_EDIT_NOT_FOUND = "失敗 — 作品が見つからない（`{id}`｜FP-ART-EDIT-01）"
ADM_ART_EDIT_NOOP = "失敗 — 変える項目が無いよ（`FP-ART-EDIT-02`）"
ADM_ART_PROMOTE_OK = (
    "待機から {promoted} 枚をガチャへ入れたよ。"
    "{retire_part}"
    "今月の残枠は {remaining} 枚。"
)
ADM_ART_PROMOTE_RETIRE = (
    "古い {retired} 枚は排出停止にした。保存期限は {until} まで。"
)
ADM_ART_PROMOTE_EMPTY = "失敗 — 待機が空だよ（`FP-ART-PROMOTE-01`）"
ADM_ART_PROMOTE_QUOTA = (
    "失敗 — 今月の投入枠がもうない。"
    "来月になるか、枠の設定を確認してね（`FP-ART-PROMOTE-02`）"
)
ADM_ART_RETIRE_OK = (
    "`{id}` を排出停止にしたよ。"
    "保存期限は {until} まで。所持者 {owners} 人"
)
ADM_ART_RETIRE_DELETED = "`{id}` を削除したよ（所持者0）"
ADM_ART_RETIRE_ALREADY = (
    "`{id}` はすでに保存期限付きだよ（期限 {until}）"
)
ADM_ART_DELETE_OK = "`{id}` を削除したよ"
ADM_ART_DELETE_SAVE = (
    "`{id}` を排出停止にしたよ。"
    "保存期限は {until} まで。所持者 {owners} 人"
)
ADM_ART_DELETE_NEED_FORCE = (
    "失敗 — 所持者あり｜保存期限中。"
    "即削除するなら force: true（`FP-ART-DELETE-01`）\n"
    "ID `{id}` 所持者 {owners} 人｜期限 {until}"
)
ADM_ART_STATS = (
    "作品ガチャのいま\n"
    "ガチャ側 {gacha}｜待機 {waiting}｜保存期限中 {save_until}\n"
    "今月の投入（{month}）{used}/{max}（残 {remaining}）\n"
    "DM失敗ログ： {dm_fail} 件"
)
ADM_ART_RENAME_OK = "`{id}` のタイトルを {label} にしたよ"
ADM_SHOP_SETUP = "ショップパネルを設置｜更新したよ"
ADM_QUESTION_SETUP = "おしーそへ送るパネルを設置｜更新したよ"

MSG_STOCK_LOW_HEADER = "⚠ **在庫残りわずか**（運営補充）\n────────────────\n"
MSG_STOCK_LOW_LINE = "・{label}　いま **{count}**（閾値 {thr} 以下）"
MSG_STOCK_LABEL_PET_WAITING = "おしーそペット待機"
MSG_STOCK_LABEL_ART_WAITING = "みんなの作品待機"
MSG_STOCK_LABEL_POLL_POOL = "アンケートプール"

MSG_QUESTION_PANEL_HEADER = (
    "📮 **おしーそへ送る**\n"
    "\n"
    "おしーそ／運営への連絡はここからどうぞ"
)
MSG_QUESTION_PANEL_SECTION_PAID = (
    "■ 残Ptで送る\n"
    "📮 質問する **{cost} Pt**/回　…　公開回答は **{public_channel}**\n"
    "🎮 配信リクエスト **{stream_cost} Pt**/回　…　公開なし・返事はDM"
)
MSG_QUESTION_PANEL_SECTION_FREE = (
    "■ 無料で送る（おしーそへDM）\n"
    "ファンレター 1日 **{letter_day}** 通まで　｜　企画・コラボ 1日 **{collab_day}** 回まで\n"
    "公開チャンネルには出さないよ。ファンレターは届いたら完了、企画・コラボは返事があるよ"
)
MSG_QUESTION_PANEL_SECTION_INQUIRY = (
    "■ 運営へのお問い合わせ\n"
    "サーバー運営への連絡　1日 **{inquiry_day}** 回まで\n"
    "公開しないよ。返事はDMで届くよ"
)
MSG_QUESTION_PANEL_SECTION_RULES = (
    "■ きまり\n"
    "・{cd_line}\n"
    "・質問は基本匿名。チェックを外すと公開にメンションが出るよ"
)
MSG_QUESTION_PANEL_CD_SEC = "送ったあと、だいたい {seconds} 秒は次を送れないよ"
MSG_QUESTION_PANEL_CD_MIN = "送ったあと、だいたい {minutes} 分は次を送れないよ"
MSG_QUESTION_PANEL_CD_HOUR = "送ったあと、だいたい {hours} 時間は次を送れないよ"
MSG_BTN_QUESTION_ASK = "質問する（{price} Pt）"
MSG_BTN_QUESTION_STREAM = "配信リクエスト（{price} Pt）"
MSG_BTN_QUESTION_LETTER = "ファンレター（無料）"
MSG_BTN_QUESTION_COLLAB = "企画・コラボ（無料）"
MSG_BTN_QUESTION_INQUIRY = "お問い合わせ（無料）"
MSG_QUESTION_DAY_CAP = "今日の回数がいっぱいになったよ。日付が変わってからまた送ってね"
MSG_QUESTION_KIND_QUESTION = "質問"
MSG_QUESTION_KIND_STREAM = "配信リクエスト"
MSG_QUESTION_KIND_LETTER = "ファンレター"
MSG_QUESTION_KIND_COLLAB = "企画・コラボ"
MSG_QUESTION_KIND_INQUIRY = "お問い合わせ"
MSG_QUESTION_KIND_EMOJI_QUESTION = "📮"
MSG_QUESTION_KIND_EMOJI_STREAM = "🎮"
MSG_QUESTION_KIND_EMOJI_LETTER = "💌"
MSG_QUESTION_KIND_EMOJI_COLLAB = "🤝"
MSG_QUESTION_KIND_EMOJI_INQUIRY = "📨"
MSG_BTN_QUESTION_ANSWER = "回答"
MSG_BTN_QUESTION_REJECT = "却下"
MSG_BTN_QUESTION_REJECT_CONFIRM = "却下を確定"
MSG_QUESTION_MODAL_TITLE = "質問を送る"
MSG_QUESTION_MODAL_ANON = "匿名にする"
MSG_QUESTION_MODAL_ANON_DESC = "オフにすると公開にメンションが出るよ"
MSG_QUESTION_MODAL_BODY = "質問内容"
MSG_QUESTION_MODAL_BODY_DESC = "公開されても大丈夫な内容で書いてね"
MSG_QUESTION_MODAL_BODY_PH = "聞きたいことを書いてね"
MSG_QUESTION_MODAL_STREAM_BODY = "リクエスト内容"
MSG_QUESTION_MODAL_STREAM_BODY_DESC = "やってほしい配信の内容を書いてね"
MSG_QUESTION_MODAL_STREAM_BODY_PH = "例）深夜の雑談配信希望"
MSG_QUESTION_MODAL_LETTER_BODY = "本文"
MSG_QUESTION_MODAL_LETTER_BODY_DESC = "おしーそへ宛てて書いてね（公開チャンネルには出ないよ）"
MSG_QUESTION_MODAL_LETTER_BODY_PH = "伝えたいことを書いてね"
MSG_QUESTION_MODAL_COLLAB_BODY = "企画・コラボ内容"
MSG_QUESTION_MODAL_COLLAB_BODY_DESC = "企画やコラボの提案を書いてね（公開チャンネルには出ないよ）"
MSG_QUESTION_MODAL_COLLAB_BODY_PH = "例）コラボ企画の案"
MSG_QUESTION_MODAL_INQUIRY_BODY = "お問い合わせ内容"
MSG_QUESTION_MODAL_INQUIRY_BODY_DESC = "運営への連絡を書いてね（公開チャンネルには出ないよ）"
MSG_QUESTION_MODAL_INQUIRY_BODY_PH = "例）不具合の報告・ルールの確認"
MSG_QUESTION_MODAL_ANSWER_TITLE = "回答を書く"
MSG_QUESTION_MODAL_ANSWER_Q = "【{kind}】"
MSG_QUESTION_MODAL_ANSWER = "回答"
MSG_QUESTION_MODAL_ANSWER_PH = "回答を書いてね"
MSG_QUESTION_REJECT_OTHER_PH = "却下理由を書いてね"
MSG_QUESTION_SENT = (
    "質問を受け付けたよ。おしーその返事を待っててね。\n"
    "{cost_line}\n"
    "{name_line}\n"
    "\n"
    "{question_block}"
)
MSG_QUESTION_SENT_LETTER = (
    "ファンレターを届けたよ。おしーそに届いてるはずだよ。\n"
    "{cost_line}\n"
    "{name_line}\n"
    "\n"
    "{question_block}"
)
MSG_QUESTION_SENT_COLLAB = (
    "企画・コラボを届けたよ。おしーその返事を待っててね。\n"
    "{cost_line}\n"
    "{name_line}\n"
    "\n"
    "{question_block}"
)
MSG_QUESTION_SENT_INQUIRY = (
    "お問い合わせを受け付けたよ。運営の返事を待っててね。\n"
    "{cost_line}\n"
    "{name_line}\n"
    "\n"
    "{question_block}"
)
MSG_QUESTION_RECEIPT_DM_PREFIX = "📩 **送信控え**\n────────────────\n"
MSG_QUESTION_RECEIPT_DM_MISS = (
    "※ Discord のDMに控えを送れなかったよ（DM拒否など）。この画面の内容を控えておいてね。"
)
MSG_QUESTION_DM_TO_OSHI = (
    "{emoji} **{kind}** `{id}`\n"
    "────────────────\n"
    "送信者：{display}（`{user_id}`）\n"
    "消費：{cost_label}\n"
    "\n"
    "{question_block}"
)
MSG_QUESTION_DM_DELIVERED = (
    "✅ **配達済み**\n"
    "{emoji} **{kind}** `{id}`\n"
    "────────────────\n"
    "送信者：{display}（`{user_id}`）\n"
    "\n"
    "{question_block}"
)
MSG_QUESTION_SENT_NAME_ANON = "公開の表示： **匿名**"
MSG_QUESTION_SENT_NAME_PUBLIC = "公開の表示： {mention}"
MSG_QUESTION_SENT_NAME_SENDER = "送り主： {mention}"
MSG_QUESTION_SENT_FREE = "（今回は無料だよ）"
MSG_QUESTION_SENT_PAID = "（**−{cost} Pt**｜残Pt **{wallet} Pt**）"
MSG_QUESTION_EXCLUDED = "この機能はいま使えないみたい…"
MSG_QUESTION_COOLDOWN = "まだ少し間を空けてね。あと {left} でまた送れるよ"
MSG_QUESTION_INSUFFICIENT = "残Ptが足りないよ（必要 **{cost} Pt**｜いま **{wallet} Pt**）"
MSG_QUESTION_EMPTY = "質問を書いてね"
MSG_QUESTION_FAIL = (
    "うまくいかなかったみたい…ちょっと待って、もう一度試してみてね。\n"
    "直らないときは、このコードを管理者に教えてね。\n"
    "エラーコード: `{code}`"
)
MSG_QUESTION_STAFF = (
    "{emoji} **{kind}** `{id}`\n"
    "────────────────\n"
    "公開名：{display}\n"
    "消費：{cost_label}\n"
    "\n"
    "{question_block}"
)
MSG_QUESTION_STAFF_COST_FREE = "無料"
MSG_QUESTION_STAFF_COST_PAID = "**{cost} Pt**"
MSG_QUESTION_STAFF_ANSWERED = (
    "✅ **回答済み**\n"
    "{emoji} **{kind}** `{id}`\n"
    "────────────────\n"
    "公開名：{display}\n"
    "回答者：{answerer}\n"
    "\n"
    "{question_block}\n"
    "\n"
    "{answer_block}"
)
MSG_QUESTION_STAFF_REJECTED = (
    "❌ **却下**\n"
    "{emoji} **{kind}** `{id}`\n"
    "────────────────\n"
    "公開名：{display}\n"
    "対応者：{answerer}\n"
    "返金：{refund_label}\n"
    "\n"
    "{question_block}\n"
    "\n"
    "{reason_block}"
)
MSG_QUESTION_STAFF_REFUND_NONE = "なし（無料）"
MSG_QUESTION_STAFF_REFUND_PAID = "**{cost} Pt** を残Ptへ戻した"
MSG_QUESTION_LETTER_TITLE = "{emoji} {kind}（from {who}）"
MSG_QUESTION_DM_LETTER_TITLE = "📩 送った内容"
MSG_QUESTION_PUBLIC = (
    "{question_block}\n"
    "\n"
    "{answer_block}\n"
    "\n"
    "-# 📮 質問するなら {channel} へ"
)
MSG_QUESTION_ANSWER_LABEL = "■回答"
MSG_QUESTION_REASON_LABEL = "■却下理由"
MSG_QUESTION_ANSWER_OK = "公開チャンネルに回答を出したよ"
MSG_QUESTION_ANSWER_OK_DM = "送信者へ回答をDMしたよ"
MSG_QUESTION_ANSWER_OK_DM_FAIL = "回答は記録したよ。送信者へDMできなかった（DM拒否の可能性）"
MSG_QUESTION_ANSWER_DM = (
    "✅ **返事が届いたよ**\n"
    "────────────────\n"
    "{question_block}\n"
    "\n"
    "{answer_block}"
)
MSG_QUESTION_ANSWER_DM_SUBJECT = "📩 送った内容"
MSG_QUESTION_REJECT_PICK = (
    "却下理由を選んでね。\n"
    "「その他」なら内容を書いたあと、**却下を確定**を押してね"
)
MSG_QUESTION_REJECT_PICK_READY = "よければ **却下を確定** を押してね"
MSG_QUESTION_REJECT_DONE = "却下済みだよ。この画面の操作はもう使えないよ"
MSG_QUESTION_REJECT_SELECT_PH = "却下理由を選択"
MSG_QUESTION_REJECT_OTHER_TITLE = "却下理由（その他）"
MSG_QUESTION_REJECT_OTHER_LABEL = "理由"
MSG_QUESTION_REJECT_OTHER_EMPTY = "理由を書いてね"
MSG_QUESTION_REJECT_NEED_REASON = "先に却下理由を選んでね"
MSG_QUESTION_REJECT_OK = "却下したよ{refund_extra}\n{dm_line}"
MSG_QUESTION_REJECT_REFUND = "（残Ptを返した）"
MSG_QUESTION_REJECT_DM_OK = "送信者へDMで理由を送ったよ"
MSG_QUESTION_REJECT_DM_FAIL = "送信者へDMできなかった（DM拒否の可能性）"
MSG_QUESTION_REJECT_DM = (
    "❌ **今回は回答できなかったよ**\n"
    "────────────────\n"
    "{question_block}\n"
    "\n"
    "{reason_block}\n"
    "\n"
    "{refund_line}\n"
    "また聞きたいことがあったら、質問箱から送ってね"
)
MSG_QUESTION_REJECT_DM_REFUND = "消費した **{cost} Pt** は残Ptに戻してあるよ"
MSG_QUESTION_REJECT_DM_REFUND_NONE = "（今回は無料分だったよ）"
MSG_QUESTION_PERM = "回答・却下の権限がないよ"
MSG_QUESTION_GONE = "この質問はもう処理済みか、見つからないよ"
MSG_QUESTION_BUSY = "いま {who} が対応中だよ。終わるか外れるまで待ってね（最長およそ15分）"
ADM_SHOP_SETUP_ROLE_WARN = (
    "ショップパネルを設置｜更新したよ\n"
    "色ロールの位置調整で警告が出た：\n{detail_block}"
)
ADM_COLOR_MIGRATE = "色ロール所持を取り込んだよ（{count} 人）"
ADM_COLOR_NONE = (
    "失敗 — 色商品がカタログにない。"
    "先に色を追加してね（`FP-COLOR-CATALOG-01`）"
)
ADM_SHOP_ITEM_LIST = "ショップ商品 {count} 件\n{preview}"
ADM_SHOP_ITEM_EMPTY = "カタログはいま空だよ"
ADM_SHOP_ITEM_ADDED = (
    "商品を追加したよ（`{id}`）\n"
    "パネル本文を直すなら `/fanpoint shop setup`"
)
ADM_SHOP_ITEM_EDITED = "商品を更新したよ（`{id}`）"
ADM_SHOP_ITEM_REMOVED = "商品を削除したよ（`{id}`）"
ADM_SHOP_REPRICE_NEED_CONFIRM = (
    "失敗 — 一括上書きするには `confirm=true` が必要（`FP-SHOP-REPRICE-01`）"
)
ADM_SHOP_REPRICE_OK = (
    "完了: カタログ値段を現行既定へ揃えたよ"
    "（色 {color}・肩書き {shoulder}・シール {seal}）"
)
ADM_SHOP_ITEM_SHOW = "商品詳細\n{detail_block}"
ADM_SHOP_ITEM_NOT_FOUND = "失敗 — 商品 `{id}` が見つからない（`FP-SHOP-ITEM-01`）"
ADM_SHOP_ITEM_DUP = "失敗 — 商品 id `{id}` はもうある（`FP-SHOP-ITEM-02`）"
ADM_SHOP_ITEM_BAD_KIND = "失敗 — 種別がおかしい（`FP-SHOP-ITEM-03`）"
ADM_SHOP_ITEM_NEED_ROLE = "失敗 — 色商品にはロール指定が必要（`FP-SHOP-ITEM-04`）"
ADM_SHOP_ITEM_NEED_LABEL = "失敗 — 表示名を入れてね（`FP-SHOP-ITEM-05`）"
ADM_SHOP_ITEM_WRONG_KIND = (
    "失敗 — 種別が違う"
    "（期待： {expected}｜実際： {actual}）（`FP-SHOP-ITEM-06`）"
)
ADM_SHOP_ITEM_ROLE_CREATE_FAIL = (
    "失敗 — ロールを作れなかった（{detail}）（`FP-SHOP-ITEM-07`）"
)
ADM_SHOP_ITEM_ROLE_DUP = (
    "失敗 — そのロールは商品 `{id}` で使われてる（`FP-SHOP-ITEM-09`）"
)
ADM_SHOP_ITEM_NEED_COLOR = (
    "失敗 — 新規色ロールにはカラーコードが必要"
    "（例： `#FF9900`）（`FP-SHOP-ITEM-10`）"
)
ADM_SHOP_ITEM_BAD_COLOR = "失敗 — {detail}（`FP-SHOP-ITEM-11`）"
ADM_SHOP_ITEM_ADDED_WARN = (
    "商品を追加したよ（`{id}`）\n注意： {warn}\n"
    "パネル更新は `/fanpoint shop setup`"
)
ADM_RANK_SETUP = "ランキングパネルを設置｜更新したよ"
ADM_RANK_REFRESH = "ランキングを更新したよ"
ADM_HISTORY_POSTED = "{month} の履歴を投稿したよ"
ADM_HISTORY_EMPTY = (
    "失敗 — {month} のアーカイブがない（`FP-HIST-EMPTY-01`）"
)
ADM_HISTORY_NO_CH = (
    "失敗 — 履歴CHが未設定か取得できなかった。"
    "環境変数を確認してね（`FP-HIST-ENV-01`）"
)
# 権限なしの一般ユーザーにも見えるので、ユーザー向けトーンにする
ADM_NOT_ADMIN = "このコマンドは管理用だよ。使えるロールが付いてないみたい"
ADM_NOT_SENIOR = "ロール権限が足りないから、この操作はできないよ"
ADM_DISABLED = "いまはこの機能がオフになってるよ"
