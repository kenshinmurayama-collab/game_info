"""Fetcherモジュール"""

from .base import BaseFetcher, FetchResult
from .rss import RSSFetcher
from .html import HTMLFetcher

__all__ = ["BaseFetcher", "FetchResult", "RSSFetcher", "HTMLFetcher"]
