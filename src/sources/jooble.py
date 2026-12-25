from __future__ import annotations

import os
from typing import Any

from ..models import Job
from .base import make_session, safe_post_json, strip_html


def fetch_jooble(queries: list[dict[str, str]]) -> tuple[list[Job], dict[str, Any]]:
    """Fetch Romanian jobs from Jooble REST API when JOOBLE_API_KEY is configured."""
    api_key = (os.environ.get("JOOBLE_API_KEY") or "").strip()
    if not api_key:
        return [], {
            "name": "jooble.org (RO)",
            "kind": "optional_api",
            "status": "skipped (no JOOBLE_API_KEY)",
            "fetched": 0,
            "errors": 0,
        }

    # Support custom regional host if a friend uses another country key (defaults to ro.jooble.org)
    host = (os.environ.get("JOOBLE_HOST") or "ro.jooble.org").strip()
    endpoint = f"https://{host}/api/{api_key}"
    session = make_session()
    jobs: list[Job] = []
    seen_urls: set[str] = set()
    errors = 0

    for q in queries:
        keywords = (q.get("keywords") or "").strip()
        location = (q.get("location") or "Bucharest").strip()
        if not keywords:
            continue
        try:
            data = safe_post_json(
                session,
                endpoint,
                {"keywords": keywords, "location": location, "page": 1, "resultonpage": 30},
                timeout=15,
            )
        except Exception as exc:
            errors += 1
            print(f"[WARN] Jooble error ({keywords}): {exc}")
            continue

        for item in data.get("jobs", []):
            title = (item.get("title") or "").strip()
            url = (item.get("link") or "").strip()
            if not title or not url or url in seen_urls:
                continue
            seen_urls.add(url)
            jobs.append(
                Job(
                    title=title,
                    company=(item.get("company") or "Unknown").strip(),
                    location=(item.get("location") or location).strip(),
                    url=url,
                    source="jooble.org",
                    description=strip_html(item.get("snippet")),
                    posted_at=item.get("updated"),
                    salary=(item.get("salary") or None),
                )
            )

    stat = {
        "name": "jooble.org (RO)",
        "kind": "optional_api",
        "status": "ok" if jobs or errors == 0 else "error",
        "fetched": len(jobs),
        "errors": errors,
    }
    return jobs, stat
