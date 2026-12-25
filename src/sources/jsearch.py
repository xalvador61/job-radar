from __future__ import annotations

import os
from typing import Any

from ..models import Job
from ..state import StateStore
from .base import make_session, safe_get_json, strip_html


JSEARCH_URL = "https://jsearch.p.rapidapi.com/search"


def fetch_jsearch(
    queries: list[str],
    state: StateStore,
    interval_hours: float = 4.0,
) -> tuple[list[Job], dict[str, Any]]:
    """Fetch Google for Jobs listings via RapidAPI JSearch when JSEARCH_API_KEY is configured.

    Automatically throttled by interval_hours so 24/7 cron scans stay comfortably inside
    the RapidAPI free tier (~200 requests/month).
    """
    api_key = (os.environ.get("JSEARCH_API_KEY") or "").strip()
    if not api_key:
        return [], {
            "name": "jsearch (Google Jobs)",
            "kind": "optional_api",
            "status": "skipped (no JSEARCH_API_KEY)",
            "fetched": 0,
            "errors": 0,
        }

    if not queries:
        return [], {
            "name": "jsearch (Google Jobs)",
            "kind": "optional_api",
            "status": "skipped (no queries)",
            "fetched": 0,
            "errors": 0,
        }

    if not state.should_run_throttled_source("jsearch", interval_hours):
        return [], {
            "name": "jsearch (Google Jobs)",
            "kind": "optional_api",
            "status": f"throttled (runs every {interval_hours:g}h)",
            "fetched": 0,
            "errors": 0,
        }

    session = make_session()
    headers = {
        "x-rapidapi-key": api_key,
        "x-rapidapi-host": "jsearch.p.rapidapi.com",
    }
    jobs: list[Job] = []
    seen_urls: set[str] = set()
    errors = 0

    for query in queries:
        try:
            data = safe_get_json(
                session,
                JSEARCH_URL,
                params={
                    "query": query,
                    "page": "1",
                    "num_pages": "1",
                    "date_posted": "3days",
                    "country": "ro",
                },
                headers=headers,
                timeout=15,
            )
        except Exception as exc:
            errors += 1
            print(f"[WARN] JSearch error ({query}): {exc}")
            continue

        for item in data.get("data", []):
            title = (item.get("job_title") or "").strip()
            url = (item.get("job_apply_link") or item.get("job_google_link") or "").strip()
            if not title or not url or url in seen_urls:
                continue
            seen_urls.add(url)

            parts = [item.get("job_city"), item.get("job_state"), item.get("job_country")]
            loc = ", ".join(str(p) for p in parts if p) or "Bucharest, Romania"
            is_remote = bool(item.get("job_is_remote"))
            publisher = (item.get("job_publisher") or "Google Jobs").strip()

            salary = None
            if item.get("job_min_salary") or item.get("job_max_salary"):
                cur = item.get("job_salary_currency") or ""
                salary = f"{item.get('job_min_salary') or ''}-{item.get('job_max_salary') or ''} {cur}".strip("- ")

            jobs.append(
                Job(
                    title=title,
                    company=(item.get("employer_name") or "Unknown").strip(),
                    location=loc,
                    url=url,
                    source=f"jsearch:{publisher}",
                    workmode="remote" if is_remote else "unknown",
                    description=strip_html(item.get("job_description")),
                    posted_at=item.get("job_posted_at_datetime_utc"),
                    salary=salary,
                )
            )

    if errors < len(queries):
        state.mark_source_run("jsearch")

    stat = {
        "name": "jsearch (Google Jobs)",
        "kind": "optional_api",
        "status": "ok" if jobs or errors == 0 else "error",
        "fetched": len(jobs),
        "errors": errors,
    }
    return jobs, stat
