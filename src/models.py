from __future__ import annotations

import hashlib
import html
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


TRACKING_QUERY_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "gh_src",
    "src",
    "ref",
    "source",
}


def strip_accents(text: str) -> str:
    """Normalize Unicode accents so 'București' and 'Bucuresti' match cleanly."""
    normalized = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def normalize_text(text: str) -> str:
    clean = strip_accents(text).lower()
    clean = re.sub(r"[^a-z0-9]+", " ", clean)
    return re.sub(r"\s+", " ", clean).strip()


def canonicalize_url(url: str) -> str:
    if not url:
        return ""
    parsed = urlparse(url.strip())
    filtered_query = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in TRACKING_QUERY_PARAMS
    ]
    clean = parsed._replace(
        scheme=parsed.scheme.lower() or "https",
        netloc=parsed.netloc.lower(),
        path=parsed.path.rstrip("/"),
        query=urlencode(sorted(filtered_query)),
        fragment="",
    )
    return urlunparse(clean)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass
class Job:
    title: str
    company: str
    location: str
    url: str
    source: str
    workmode: str = "unknown"  # "on-site" | "hybrid" | "remote" | "unknown"
    description: str = ""
    posted_at: str | None = None
    salary: str | None = None
    tags: list[str] = field(default_factory=list)

    # Enriched during filtering/state sync
    fingerprint: str = ""
    first_seen_at: str = ""
    matched_profiles: list[str] = field(default_factory=list)
    profile_matches: dict[str, dict[str, Any]] = field(default_factory=dict)
    sources: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.title = html.unescape(self.title or "").strip()
        self.company = html.unescape(self.company or "Unknown").strip()
        self.location = html.unescape(self.location or "").strip()
        self.url = canonicalize_url(self.url)
        self.source = (self.source or "unknown").strip()
        self.workmode = (self.workmode or "unknown").strip().lower()
        if not self.sources:
            self.sources = [self.source]
        if not self.fingerprint:
            self.fingerprint = self.compute_fingerprint()

    def compute_fingerprint(self) -> str:
        """Stable cross-source deduplication key based on company + title."""
        norm_company = normalize_text(self.company)
        # Drop common Romanian/global corporate suffixes so "BITDEFENDER SRL" == "Bitdefender"
        norm_company = re.sub(
            r"\b(srl|s r l|sa|s a|inc|ltd|llc|gmbh|bv|romania|hubs|group|technology|technologies|services|solutions)\b",
            "",
            norm_company,
        )
        norm_company = re.sub(r"\s+", " ", norm_company).strip() or normalize_text(self.company)
        norm_title = normalize_text(self.title)
        raw = f"{norm_company}|{norm_title}" if norm_company and norm_title else self.url
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    def to_dashboard_dict(self) -> dict[str, Any]:
        return {
            "id": self.fingerprint,
            "title": self.title,
            "company": self.company,
            "location": self.location or "Romania",
            "workmode": self.workmode,
            "url": self.url,
            "source": self.source,
            "sources": self.sources,
            "posted_at": self.posted_at,
            "first_seen_at": self.first_seen_at,
            "salary": self.salary,
            "tags": self.tags,
            "profiles": self.profile_matches,
            "excerpt": (self.description or "")[:280].strip(),
        }
