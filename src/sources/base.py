from __future__ import annotations

import html
import re
from typing import Any

import requests


USER_AGENT = "Mozilla/5.0 (compatible; JobRadar/1.0; +https://github.com)"
HTML_TAG_RE = re.compile(r"<[^>]+>")
WHITESPACE_RE = re.compile(r"\s+")


def make_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/plain, */*",
        }
    )
    return session


def strip_html(raw: str | None, max_len: int = 2500) -> str:
    if not raw:
        return ""
    text = HTML_TAG_RE.sub(" ", str(raw))
    text = html.unescape(text)
    text = WHITESPACE_RE.sub(" ", text).strip()
    return text[:max_len]


def safe_get_json(
    session: requests.Session,
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 12,
) -> Any:
    resp = session.get(url, params=params, headers=headers, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def safe_post_json(
    session: requests.Session,
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
    timeout: int = 12,
) -> Any:
    resp = session.post(url, json=payload, headers=headers, timeout=timeout)
    resp.raise_for_status()
    return resp.json()
