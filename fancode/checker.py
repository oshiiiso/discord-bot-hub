"""全ゲームの交換コードチェック処理のコアロジックを担当するモジュール。"""
import discord

from . import messages as msg
from .addition_notices import register_addition_notice
from .config import GAME_CONFIG
from .embeds import create_list_embed
from .freshness import merge_first_seen
from .logger_setup import debug_log, info_log
from .notify_roles import resolve_notify_role_id
from .scraper import fetch_latest_codes
from .storage import (
    append_history,
    load_codes_data,
    load_message_id,
    load_saved_codes,
    save_codes_data,
    save_current_codes,
    save_last_check,
    save_message_id,
    sent_codes_exists,
)


def _post_permission_warning(channel, game_name: str) -> str | None:
    """投稿できない理由。問題なければ None（定期実行はログ向け）。"""
    from bot_perms import format_perm_labels, missing_channel_perm_labels

    missing = missing_channel_perm_labels(
        channel, "view_channel", "send_messages", "embed_links"
    )
    if not missing:
        return None
    name = getattr(channel, "name", str(getattr(channel, "id", "?")))
    return (
        f"[警告] {game_name} の #{name} に投稿できない。"
        f"チャンネル（または親カテゴリ）の権限で Bot に「{format_perm_labels(missing)}」を付けてね"
        f"（`FC-PERM-01`）"
    )


def _format_addition_notice(
    *,
    codes: set[str],
    mention: str | None,
) -> str:
    """本文を組む。コードに `{}` があっても壊れない。2000字に収める。"""
    codes_line = "\n".join(f"`{c}`" for c in sorted(codes))
    count = len(codes)
    if mention:
        body = msg.MSG_ADDITION_NOTICE.replace("{mention}", mention).replace(
            "{count}", str(count)
        ).replace("{codes}", codes_line)
    else:
        body = msg.MSG_ADDITION_NOTICE_NO_ROLE.replace("{count}", str(count)).replace(
            "{codes}", codes_line
        )
    if len(body) <= 2000:
        return body
    # 長すぎるときは件数だけ残す
    if mention:
        return (
            f"{mention}新しい交換コードがついたよ（{count}件）\n"
            "くわしくはこのチャンネルの一覧を見てね"
        )[:2000]
    return (
        f"新しい交換コードがついたよ（{count}件）\n"
        "くわしくはこのチャンネルの一覧を見てね"
    )[:2000]


async def _post_addition_notice(
    bot,
    channel,
    *,
    game_key: str,
    game_name: str,
    added_codes: set[str],
) -> None:
    """新規コード時にゲームロールへ短い通知（数日で自動削除）。"""
    if not added_codes:
        return
    category = getattr(channel, "category_id", None)
    role_id = resolve_notify_role_id(
        game_key,
        int(getattr(channel, "id", 0) or 0),
        category_id=int(category) if category else None,
    )
    role = None
    if role_id:
        guild = getattr(channel, "guild", None)
        if guild is not None:
            role = guild.get_role(role_id)

    allowed = discord.AllowedMentions.none()
    if role is not None:
        from logging_config import get_logger

        from bot_perms import PERM_LABELS, log_missing_channel_perms, missing_channel_perm_labels

        # ロールが「メンション可」なら mention_everyone 不要。不可なら権限が要る
        if role.mentionable:
            allowed = discord.AllowedMentions(roles=[role])
        else:
            can_mention = log_missing_channel_perms(
                get_logger(__name__),
                channel,
                "mention_everyone",
                code="FC-PERM-02",
                context=f"FanCode追加通知:{game_name}",
            )
            if not can_mention:
                # log_missing が既に warning。運用向けに一言
                missing = missing_channel_perm_labels(channel, "mention_everyone")
                info_log(
                    f"[警告] {game_name} の追加通知でロールメンション権限が足りない。"
                    f"「{'、'.join(missing) or PERM_LABELS['mention_everyone']}」を確認"
                    "（`FC-PERM-02`）。メンションなしで投稿する。"
                )
                role = None
            else:
                allowed = discord.AllowedMentions(roles=[role])

    if role is not None:
        content = _format_addition_notice(
            codes=added_codes, mention=role.mention + " "
        )
    else:
        if role_id and role is None:
            info_log(
                f"[警告] {game_name} の追加通知ロールが見つからない "
                f"(role_id={role_id} / `FC-ROLE-01`)。メンションなしで投稿する。"
            )
        elif not role_id:
            info_log(
                f"[警告] {game_name} の追加通知用ゲームロールを解決できない"
                "（GAMEROLE_ITEMS の label／可視カテゴリ・CHを確認 / `FC-ROLE-01`）。"
                "メンションなしで投稿する。"
            )
        content = _format_addition_notice(codes=added_codes, mention=None)

    try:
        notice = await channel.send(content, allowed_mentions=allowed)
        register_addition_notice(bot, notice)
        debug_log(f"【{game_name}】追加通知を投稿しました（{len(added_codes)}件）。")
    except discord.Forbidden:
        info_log(f"[警告] {game_name} の追加通知を投稿する権限がない（`FC-PERM-01`）")
    except discord.HTTPException as e:
        info_log(f"[警告] {game_name} の追加通知の投稿に失敗しました: {e}")


async def get_game_channel(bot, channel_id: int):
    """設定チャンネルを取得する。キャッシュに無ければ API から取る。"""
    if not channel_id:
        return None
    channel = bot.get_channel(channel_id)
    if channel is not None:
        return channel
    try:
        return await bot.fetch_channel(channel_id)
    except (discord.NotFound, discord.Forbidden, discord.HTTPException) as e:
        info_log(f"[警告] チャンネル取得に失敗しました (id={channel_id}): {e}")
        return None


async def run_check_all_games(bot):
    """全ゲームのコードチェック処理本体（初回・定期実行共通）"""
    debug_log("=== 全ゲームの定期チェックを開始 ===")

    for key, config in GAME_CONFIG.items():
        try:
            channel = await get_game_channel(bot, config["channel_id"])
            if not channel:
                info_log(
                    f"[警告] {config['name']} のチャンネルが見つかりません。"
                    f"(チャンネルIDの設定を確認してください / id={config['channel_id']})"
                )
                continue
            permission_warning = _post_permission_warning(channel, config["name"])
            if permission_warning:
                info_log(permission_warning)
                continue

            is_first_run = not sent_codes_exists(key)

            current_codes = fetch_latest_codes(key, config["url"])
            if current_codes is None:
                # ページ取得やテーブル解析に失敗した場合は、
                # 「有効なコードが0件」として誤保存しないようスキップする。
                info_log(f"[警告] {config['name']} のコード取得に失敗したため、今回のチェックをスキップします。")
                continue

            saved_codes = load_saved_codes(key)
            current_keys = set(current_codes.keys())

            added_codes = current_keys - saved_codes
            removed_codes = saved_codes - current_keys

            if added_codes or removed_codes or is_first_run:
                save_current_codes(key, current_keys)

                if not is_first_run:
                    if added_codes:
                        info_log(f"【{config['name']}】新しい交換コードが追加されました: {', '.join(added_codes)}")
                        append_history(key, "added", added_codes)
                    if removed_codes:
                        del_code_str = ", ".join([f"`{c}`" for c in removed_codes])
                        info_log(f"【{config['name']}】コードが期限切れになりました: {del_code_str}")
                        append_history(key, "removed", removed_codes)

            # 一覧の固定メッセージは、変更の有無に関わらず毎回編集して
            # 「最終確認」時刻を更新する。first_seen は追加／再登場時に付与。
            previous_data = load_codes_data(key)
            codes_for_embed = merge_first_seen(
                previous_data,
                current_codes,
                added_codes=added_codes,
                stamp_new=not is_first_run,
            )
            save_codes_data(key, codes_for_embed)
            save_last_check(key)
            fixed_msg_id = load_message_id(key)
            embed = create_list_embed(config["name"], codes_for_embed, config)

            try:
                if fixed_msg_id:
                    try:
                        msg = await channel.fetch_message(fixed_msg_id)
                        await msg.edit(embed=embed)
                        debug_log(f"【{config['name']}】一覧メッセージを更新しました。")
                    except discord.HTTPException as e:
                        # 削除済みなど、編集できない場合は新規投稿し直す
                        msg = await channel.send(embed=embed)
                        save_message_id(key, msg.id)
                        info_log(
                            f"【{config['name']}】一覧メッセージを更新できなかったため、新規投稿しました: {e}"
                        )
                else:
                    msg = await channel.send(embed=embed)
                    save_message_id(key, msg.id)
                    info_log(f"【{config['name']}】新しく一覧メッセージを投稿しました。")
            except discord.Forbidden:
                info_log(
                    f"[警告] {config['name']} のチャンネルに投稿する権限がない。"
                    "チャンネル（または親カテゴリ）の権限で Bot に"
                    "「チャンネルを見る / メッセージを送信 / 埋め込みリンク」を付ける（`FC-PERM-01`）"
                )
                continue

            if added_codes and not is_first_run:
                await _post_addition_notice(
                    bot,
                    channel,
                    game_key=key,
                    game_name=config["name"],
                    added_codes=added_codes,
                )

            if not (added_codes or removed_codes or is_first_run):
                debug_log(f"【{config['name']}】変更はありません。")
        except Exception as e:
            # 1ゲームのエラーでループ全体が止まらないようにする
            info_log(f"[エラー] {config['name']} の処理中に例外が発生しました: {e}")

    debug_log("=== 全ゲームのチェックが完了しました ===")
