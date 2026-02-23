"""URL・タイトル正規化のテスト"""

import pytest

from app.parsers.normalizers import (
    compute_content_hash,
    extract_date_from_text,
    normalize_title,
    normalize_url,
)


class TestNormalizeUrl:
    """normalize_url のテスト"""

    def test_removes_utm_parameters(self):
        url = "https://example.com/news?utm_source=twitter&utm_medium=social&id=123"
        result = normalize_url(url)
        assert "utm_source" not in result
        assert "utm_medium" not in result
        assert "id=123" in result

    def test_removes_gclid(self):
        url = "https://example.com/page?gclid=abc123&foo=bar"
        result = normalize_url(url)
        assert "gclid" not in result
        assert "foo=bar" in result

    def test_removes_fbclid(self):
        url = "https://example.com/page?fbclid=xyz789"
        result = normalize_url(url)
        assert "fbclid" not in result

    def test_removes_fragment(self):
        url = "https://example.com/page#section1"
        result = normalize_url(url)
        assert "#section1" not in result

    def test_normalizes_trailing_slash(self):
        url1 = "https://example.com/path/"
        url2 = "https://example.com/path"
        assert normalize_url(url1) == normalize_url(url2)

    def test_lowercases_scheme_and_host(self):
        url = "HTTPS://EXAMPLE.COM/Path"
        result = normalize_url(url)
        assert result.startswith("https://example.com")

    def test_empty_url(self):
        assert normalize_url("") == ""
        assert normalize_url(None) == ""

    def test_preserves_path(self):
        url = "https://example.com/news/2026/article-title"
        result = normalize_url(url)
        assert "/news/2026/article-title" in result


class TestNormalizeTitle:
    """normalize_title のテスト"""

    def test_removes_leading_trailing_spaces(self):
        title = "  タイトル  "
        assert normalize_title(title) == "タイトル"

    def test_normalizes_unicode(self):
        # 全角数字 → 半角
        title = "２０２６年"
        result = normalize_title(title)
        assert "2026" in result

    def test_normalizes_fullwidth_space(self):
        title = "タイトル　サブタイトル"
        result = normalize_title(title)
        assert "　" not in result
        assert " " in result

    def test_normalizes_multiple_spaces(self):
        title = "タイトル    サブタイトル"
        result = normalize_title(title)
        assert "    " not in result
        assert "タイトル サブタイトル" == result

    def test_normalizes_dashes(self):
        # 全角マイナス、emダッシュ等を統一
        title = "タイトル—サブタイトル"
        result = normalize_title(title)
        assert "-" in result

    def test_normalizes_quotes(self):
        title = "'タイトル'"
        result = normalize_title(title)
        assert "'" in result

    def test_empty_title(self):
        assert normalize_title("") == ""
        assert normalize_title(None) == ""


class TestComputeContentHash:
    """compute_content_hash のテスト"""

    def test_returns_hex_string(self):
        result = compute_content_hash("test content")
        assert len(result) == 16
        assert all(c in "0123456789abcdef" for c in result)

    def test_same_content_same_hash(self):
        content = "同じ内容のテキスト"
        hash1 = compute_content_hash(content)
        hash2 = compute_content_hash(content)
        assert hash1 == hash2

    def test_different_content_different_hash(self):
        hash1 = compute_content_hash("内容A")
        hash2 = compute_content_hash("内容B")
        assert hash1 != hash2

    def test_normalizes_before_hashing(self):
        # 空白の違いは正規化される
        hash1 = compute_content_hash("タイトル  サブ")
        hash2 = compute_content_hash("タイトル サブ")
        assert hash1 == hash2

    def test_empty_content(self):
        assert compute_content_hash("") == ""
        assert compute_content_hash(None) == ""


class TestExtractDateFromText:
    """extract_date_from_text のテスト"""

    def test_extracts_slash_format(self):
        text = "発売日: 2026/3/21"
        result = extract_date_from_text(text)
        assert result == "2026-03-21"

    def test_extracts_hyphen_format(self):
        text = "Release: 2026-03-21"
        result = extract_date_from_text(text)
        assert result == "2026-03-21"

    def test_extracts_dot_format(self):
        text = "2026.3.21 発売予定"
        result = extract_date_from_text(text)
        assert result == "2026-03-21"

    def test_extracts_japanese_format(self):
        text = "2026年3月21日に発売"
        result = extract_date_from_text(text)
        assert result == "2026-03-21"

    def test_returns_none_for_no_date(self):
        text = "発売日未定"
        result = extract_date_from_text(text)
        assert result is None

    def test_empty_text(self):
        assert extract_date_from_text("") is None
        assert extract_date_from_text(None) is None
