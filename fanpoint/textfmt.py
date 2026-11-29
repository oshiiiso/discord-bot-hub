"""表示用テキスト整形。"""

from __future__ import annotations


def fence(text: str) -> str:
    """Discord コードブロック。1行は内側改行なし（余白を抑える）。

    ID・表・技術ダンプ向け。ユーザーの文章には quote を優先。
    """
    body = (text or "").replace("```", "'''")
    if "\n" not in body:
        return f"```{body}```"
    return f"```\n{body}\n```"


def quote(text: str) -> str:
    """Discord 引用。各行先頭に > 。空行は `> `（スペース付き）にして裸の > を出さない。"""
    body = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    if not body.strip():
        return "> "
    lines = body.split("\n")
    return "\n".join(f"> {line}" if line != "" else "> " for line in lines)


def quote_titled(title: str, body: str) -> str:
    """引用ブロックの1行目を太字タイトル、続きを本文。"""
    head = f"> **{(title or '').strip() or '—'}**"
    body_s = (body or "").replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    if not body_s.strip():
        return f"{head}\n> "
    return f"{head}\n{quote(body_s)}"


def labeled_plain(label: str, body: str) -> str:
    """■回答 のような見出し＋本文（引用なし）。"""
    text = (body or "").replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    return f"{label}\n{text or '—'}"


def labeled_quote(label: str, body: str) -> str:
    """■見出しの下に引用本文。"""
    text = (body or "").replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    return f"{label}\n{quote(text or '—')}"
