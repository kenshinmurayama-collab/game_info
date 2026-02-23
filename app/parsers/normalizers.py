"""URL・タイトル正規化処理"""

import hashlib
import re
import unicodedata
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

# 除去するクエリパラメータのプレフィックス
REMOVE_QUERY_PREFIXES = ("utm_", "gclid", "fbclid", "ref", "source", "campaign")


def normalize_url(url: str) -> str:
    """
    URLを正規化する
    - utm_*, gclid, fbclid等のトラッキングパラメータを除去
    - 末尾スラッシュを統一
    - フラグメント（#以降）を除去
    """
    if not url:
        return ""

    try:
        parsed = urlparse(url)

        # クエリパラメータをフィルタリング
        if parsed.query:
            params = parse_qs(parsed.query, keep_blank_values=True)
            filtered_params = {
                k: v
                for k, v in params.items()
                if not any(k.lower().startswith(prefix) for prefix in REMOVE_QUERY_PREFIXES)
            }
            new_query = urlencode(filtered_params, doseq=True) if filtered_params else ""
        else:
            new_query = ""

        # フラグメントを除去し、パスの末尾スラッシュを統一
        path = parsed.path.rstrip("/") if parsed.path != "/" else "/"

        normalized = urlunparse(
            (
                parsed.scheme.lower(),
                parsed.netloc.lower(),
                path,
                parsed.params,
                new_query,
                "",  # フラグメントを除去
            )
        )

        return normalized

    except Exception:
        return url


def normalize_title(title: str) -> str:
    """
    タイトルを正規化する
    - Unicode正規化（NFKC）
    - 空白の統一（全角→半角、連続空白→単一空白）
    - 前後の空白除去
    - 記号の揺れを統一
    """
    if not title:
        return ""

    # Unicode正規化（NFKC: 互換文字を正規形に）
    normalized = unicodedata.normalize("NFKC", title)

    # 全角スペースを半角に
    normalized = normalized.replace("\u3000", " ")

    # 連続する空白を単一スペースに
    normalized = re.sub(r"\s+", " ", normalized)

    # 前後の空白を除去
    normalized = normalized.strip()

    # よくある記号の揺れを統一
    replacements = {
        "\u2212": "-",  # 全角マイナス (MINUS SIGN)
        "\u2010": "-",  # ハイフン (HYPHEN)
        "\u2013": "-",  # enダッシュ (EN DASH)
        "\u2014": "-",  # emダッシュ (EM DASH)
        "\u301C": "~",  # 波ダッシュ (WAVE DASH)
        "\uFF5E": "~",  # 全角チルダ (FULLWIDTH TILDE)
        "\uFF1A": ":",  # 全角コロン (FULLWIDTH COLON)
        "\uFF0F": "/",  # 全角スラッシュ (FULLWIDTH SOLIDUS)
        "\u2018": "'",  # LEFT SINGLE QUOTATION MARK
        "\u2019": "'",  # RIGHT SINGLE QUOTATION MARK
        "\u201C": '"',  # LEFT DOUBLE QUOTATION MARK
        "\u201D": '"',  # RIGHT DOUBLE QUOTATION MARK
    }
    for old, new in replacements.items():
        normalized = normalized.replace(old, new)

    return normalized


def compute_content_hash(content: str) -> str:
    """
    コンテンツのハッシュ値を計算する（更新検知用）
    - タイトル+本文等の結合文字列を想定
    - SHA256の先頭16文字を返す
    """
    if not content:
        return ""

    # 正規化してからハッシュ
    normalized = normalize_title(content)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def extract_date_from_text(text: str) -> str | None:
    """
    テキストから日付を抽出する
    - YYYY/MM/DD, YYYY-MM-DD, YYYY.MM.DD 形式
    - 日本語形式（2026年3月21日）
    """
    if not text:
        return None

    # YYYY/MM/DD or YYYY-MM-DD or YYYY.MM.DD
    match = re.search(r"(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})", text)
    if match:
        year, month, day = match.groups()
        return f"{year}-{int(month):02d}-{int(day):02d}"

    # 日本語形式
    match = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", text)
    if match:
        year, month, day = match.groups()
        return f"{year}-{int(month):02d}-{int(day):02d}"

    return None
