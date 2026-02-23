"""HTML Fetcher"""

import logging
import re
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

from .base import BaseFetcher, FetchResult

logger = logging.getLogger(__name__)

JST = ZoneInfo("Asia/Tokyo")

# User-Agent
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


class HTMLFetcher(BaseFetcher):
    """HTMLページをスクレイピングするFetcher"""

    def __init__(self, source_config: dict, timeout: int = 30):
        super().__init__(source_config)
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})

    def fetch(self) -> FetchResult:
        """
        HTMLページを取得してパースする

        Returns:
            FetchResult: 取得結果
        """
        try:
            logger.info(f"[{self.source_id}] Fetching HTML: {self.url}")

            response = self.session.get(self.url, timeout=self.timeout)
            response.raise_for_status()

            # エンコーディング自動検出
            response.encoding = response.apparent_encoding or "utf-8"

            soup = BeautifulSoup(response.text, "lxml")

            # ソースIDに応じたパーサーを選択
            parser_method = self._get_parser_method()
            items = parser_method(soup)

            logger.info(f"[{self.source_id}] Fetched {len(items)} items")

            return FetchResult(
                source_id=self.source_id,
                url=self.url,
                success=True,
                items=items,
            )

        except requests.RequestException as e:
            logger.error(f"[{self.source_id}] Request error: {e}")
            return FetchResult(
                source_id=self.source_id,
                url=self.url,
                success=False,
                error=str(e),
            )
        except Exception as e:
            logger.error(f"[{self.source_id}] Parse error: {e}")
            return FetchResult(
                source_id=self.source_id,
                url=self.url,
                success=False,
                error=str(e),
            )

    def _get_parser_method(self):
        """ソースIDに応じたパーサーメソッドを返す"""
        parsers = {
            "famitsu_schedule_ps5": self._parse_famitsu_schedule,
            "nintendo_news_us": self._parse_nintendo_whatsnew,
            "nintendo_direct_archive": self._parse_nintendo_direct_archive,
            "my_nintendo_store_coming_soon": self._parse_nintendo_coming_soon,
            "sie_press": self._parse_sie_press,
        }
        return parsers.get(self.source_id, self._parse_generic)

    def _parse_famitsu_schedule(self, soup: BeautifulSoup) -> list[dict]:
        """ファミ通 発売予定表をパース"""
        items = []

        # 発売予定テーブルを探す
        tables = soup.find_all("table")
        for table in tables:
            rows = table.find_all("tr")
            for row in rows:
                cells = row.find_all(["td", "th"])
                if len(cells) < 2:
                    continue

                # タイトルとリンクを探す
                link = row.find("a")
                if not link:
                    continue

                title = link.get_text(strip=True)
                href = link.get("href", "")
                if not title or not href:
                    continue

                # 絶対URLに変換
                if href.startswith("/"):
                    href = f"https://www.famitsu.com{href}"

                # 発売日を探す（テーブルのセルから）
                release_date = None
                for cell in cells:
                    text = cell.get_text(strip=True)
                    date_match = re.search(r"(\d{4})[/.-](\d{1,2})[/.-](\d{1,2})", text)
                    if date_match:
                        y, m, d = date_match.groups()
                        release_date = f"{y}-{int(m):02d}-{int(d):02d}"
                        break

                items.append(
                    self._create_item(
                        title=title,
                        url=href,
                        description=f"発売予定: {release_date}" if release_date else "",
                        extra={"release_date": release_date},
                    )
                )

        return items

    def _parse_nintendo_whatsnew(self, soup: BeautifulSoup) -> list[dict]:
        """Nintendo US What's New をパース"""
        items = []

        # ニュース記事を探す
        articles = soup.find_all("article") or soup.find_all(class_=re.compile(r"news|article|item"))

        for article in articles:
            link = article.find("a")
            if not link:
                continue

            title_elem = article.find(["h2", "h3", "h4"]) or link
            title = title_elem.get_text(strip=True)
            href = link.get("href", "")

            if not title or not href:
                continue

            # 絶対URLに変換
            if href.startswith("/"):
                href = f"https://www.nintendo.com{href}"

            # 日付を探す
            date_elem = article.find(class_=re.compile(r"date|time"))
            published = None
            if date_elem:
                published = self._parse_date_text(date_elem.get_text(strip=True))

            items.append(
                self._create_item(
                    title=title,
                    url=href,
                    published=published,
                )
            )

        return items

    def _parse_nintendo_coming_soon(self, soup: BeautifulSoup) -> list[dict]:
        """Nintendo US Coming Soon をパース（優先順位1）"""
        items = []

        # ゲームカードを探す
        game_cards = soup.find_all(class_=re.compile(r"game|product|card|item"))

        for card in game_cards:
            link = card.find("a")
            if not link:
                continue

            title_elem = card.find(["h2", "h3", "h4"]) or link
            title = title_elem.get_text(strip=True)
            href = link.get("href", "")

            if not title or not href:
                continue

            # 絶対URLに変換
            if href.startswith("/"):
                href = f"https://www.nintendo.com{href}"

            # 発売日を探す
            release_elem = card.find(class_=re.compile(r"release|date"))
            release_date = None
            if release_elem:
                release_date = self._extract_date(release_elem.get_text(strip=True))

            items.append(
                self._create_item(
                    title=title,
                    url=href,
                    description=f"発売予定: {release_date}" if release_date else "発売予定",
                    extra={"release_date": release_date},
                )
            )

        return items

    def _parse_nintendo_direct_archive(self, soup: BeautifulSoup) -> list[dict]:
        """Nintendo Direct Archive をパース（優先順位2）"""
        items = []

        # Direct一覧を探す
        directs = soup.find_all(class_=re.compile(r"direct|video|archive"))

        for direct in directs:
            link = direct.find("a")
            if not link:
                continue

            title_elem = direct.find(["h2", "h3", "h4"]) or link
            title = title_elem.get_text(strip=True)
            href = link.get("href", "")

            if not title or not href:
                continue

            # 絶対URLに変換
            if href.startswith("/"):
                href = f"https://www.nintendo.com{href}"

            # 日付を探す
            date_elem = direct.find(class_=re.compile(r"date|time"))
            published = None
            if date_elem:
                published = self._parse_date_text(date_elem.get_text(strip=True))

            items.append(
                self._create_item(
                    title=title,
                    url=href,
                    published=published,
                    extra={"type": "nintendo_direct"},
                )
            )

        return items

    def _parse_sie_press(self, soup: BeautifulSoup) -> list[dict]:
        """SIE プレスリリース をパース"""
        items = []

        # プレスリリース一覧を探す
        articles = soup.find_all("article") or soup.find_all(class_=re.compile(r"press|news|release"))

        for article in articles:
            link = article.find("a")
            if not link:
                continue

            title_elem = article.find(["h2", "h3", "h4"]) or link
            title = title_elem.get_text(strip=True)
            href = link.get("href", "")

            if not title or not href:
                continue

            # 絶対URLに変換
            if href.startswith("/"):
                href = f"https://sonyinteractive.com{href}"

            # 日付を探す
            date_elem = article.find(class_=re.compile(r"date|time"))
            published = None
            if date_elem:
                published = self._parse_date_text(date_elem.get_text(strip=True))

            items.append(
                self._create_item(
                    title=title,
                    url=href,
                    published=published,
                )
            )

        return items

    def _parse_generic(self, soup: BeautifulSoup) -> list[dict]:
        """汎用パーサー（記事リンクを抽出）"""
        items = []

        # 記事要素を探す
        articles = soup.find_all("article")
        if not articles:
            articles = soup.find_all(class_=re.compile(r"news|article|item|post"))

        for article in articles[:50]:  # 最大50件
            link = article.find("a")
            if not link:
                continue

            title_elem = article.find(["h1", "h2", "h3", "h4"]) or link
            title = title_elem.get_text(strip=True)
            href = link.get("href", "")

            if not title or not href or len(title) < 5:
                continue

            items.append(
                self._create_item(
                    title=title,
                    url=href,
                )
            )

        return items

    def _parse_date_text(self, text: str) -> Optional[datetime]:
        """日付テキストをパース"""
        if not text:
            return None

        # 様々な形式を試す
        patterns = [
            (r"(\d{4})[/.-](\d{1,2})[/.-](\d{1,2})", "%Y-%m-%d"),
            (r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", "%m-%d-%Y"),
            (r"(\w+)\s+(\d{1,2}),?\s+(\d{4})", None),  # "January 15, 2026"
        ]

        for pattern, fmt in patterns:
            match = re.search(pattern, text)
            if match:
                try:
                    if fmt:
                        groups = match.groups()
                        date_str = "-".join(groups)
                        dt = datetime.strptime(date_str, fmt)
                    else:
                        # 英語月名形式
                        date_str = match.group(0)
                        for month_fmt in ["%B %d, %Y", "%B %d %Y", "%b %d, %Y", "%b %d %Y"]:
                            try:
                                dt = datetime.strptime(date_str, month_fmt)
                                break
                            except ValueError:
                                continue
                        else:
                            continue

                    return dt.replace(tzinfo=JST)
                except ValueError:
                    continue

        return None

    def _extract_date(self, text: str) -> Optional[str]:
        """テキストから日付文字列を抽出"""
        if not text:
            return None

        match = re.search(r"(\d{4})[/.-](\d{1,2})[/.-](\d{1,2})", text)
        if match:
            y, m, d = match.groups()
            return f"{y}-{int(m):02d}-{int(d):02d}"

        return None
