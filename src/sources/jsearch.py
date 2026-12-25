from __future__ import annotations

import os
from typing import Any

import requests

from ..models import Job
from ..state import StateStore
from .base import make_session, safe_get_json, strip_html


OPENWEB_NINJA_URL = "https://api.openwebninja.com/jsearch/search"
RAPIDAPI_JSEARCH_URL = "https://jsearch.p.rapidapi.com/search"


def _query_jsearch(
    session: requests.Session,
    api_key: str,
    params: dict[str, str],
) -> Any:
    """Support both OpenWeb Ninja direct keys (x-api-key) and RapidAPI keys (x-rapidapi-key)."""
    # OpenWeb Ninja direct keys start with 'ak_'; RapidAPI keys are 50-char keys often containing 'msh'
    prefer_openweb = api_key.startswith("ak_")

    routes = (
        [
            (OPENWEB_NINJA_URL, {"x-api-key": api_key}),
            (RAPIDAPI_JSEARCH_URL, {"x-rapidapi-key": api_key, "x-rapidapi-host": "jsearch.p.rapidapi.com"}),
        ]
        if prefer_openweb
        else [
            (RAPIDAPI_JSEARCH_URL, {"x-rapidapi-key": api_key, "x-rapidapi-host": "jsearch.p.rapidapi.com"}),
            (OPENWEB_NINJA_URL, {"x-api-key": api_key}),
        ]
    )

    last_exc: Exception | None = None
    for idx, (url, headers) in enumerate(routes):
        try:
            return safe_get_json(session, url, params=params, headers=headers, timeout=15)
        except requests.HTTPError as exc:
            last_exc = exc
            status = exc.response.status_code if exc.response is not None else None
            if idx == 0 and status in (401, 403):
                continue
            raise
    if last_exc:
        raise last_exc
    return {}


def fetch_jsearch(
    queries: list[str],
    state: StateStore,
    interval_hours: float = 8.0,
) -> tuple[list[Job], dict[str, Any]]:
    """Fetch Google for Jobs listings via JSearch (OpenWeb Ninja or RapidAPI).

    Automatically throttled by interval_hours so 24/7 cron scans stay comfortably inside
    the free tier (200 requests/month hard limit).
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
    jobs: list[Job] = []
    seen_urls: set[str] = set()
    errors = 0

    for query in queries:
        try:
            data = _query_jsearch(
                session,
                api_key,
                params={
                    "query": query,
                    "page": "1",
                    "num_pages": "1",
                    "date_posted": "3days",
                    "country": "ro",
                },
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
