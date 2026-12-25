from __future__ import annotations

import os
import time
from typing import Any

import requests

from ..models import Job
from ..state import StateStore
from .base import make_session, strip_html


OPENWEB_V2_URL = "https://api.openwebninja.com/jsearch/search-v2"
OPENWEB_V1_URL = "https://api.openwebninja.com/jsearch/search"
RAPIDAPI_V2_URL = "https://jsearch.p.rapidapi.com/search-v2"
RAPIDAPI_V1_URL = "https://jsearch.p.rapidapi.com/search"


def _build_routes(api_key: str) -> list[tuple[str, str, dict[str, str], bool]]:
    """Return ordered (label, url, headers, is_v2) candidates based on key format."""
    rapid_headers = {
        "x-rapidapi-key": api_key,
        "x-rapidapi-host": "jsearch.p.rapidapi.com",
    }
    openweb_headers = {"x-api-key": api_key}

    # RapidAPI keys typically contain 'msh' + 'jsn' (50 chars)
    looks_rapidapi = ("msh" in api_key and "jsn" in api_key) and not api_key.startswith("ak_")
    if looks_rapidapi:
        return [
            ("rapidapi:v1", RAPIDAPI_V1_URL, rapid_headers, False),
            ("rapidapi:v2", RAPIDAPI_V2_URL, rapid_headers, True),
            ("openwebninja:v2", OPENWEB_V2_URL, openweb_headers, True),
        ]
    return [
        ("openwebninja:v2", OPENWEB_V2_URL, openweb_headers, True),
        ("openwebninja:v1", OPENWEB_V1_URL, openweb_headers, False),
        ("rapidapi:v1", RAPIDAPI_V1_URL, rapid_headers, False),
    ]


def _query_jsearch(
    session: requests.Session,
    api_key: str,
    query: str,
) -> tuple[Any, str]:
    routes = _build_routes(api_key)
    errors: list[str] = []

    for label, url, headers, is_v2 in routes:
        params: dict[str, str] = {
            "query": query,
            "date_posted": "3days",
            "country": "ro",
        }
        if not is_v2:
            params["page"] = "1"
            params["num_pages"] = "1"

        try:
            resp = session.get(url, params=params, headers=headers, timeout=20)
            if resp.status_code == 200:
                return resp.json(), label
            if resp.status_code == 429:
                time.sleep(2.0)
                resp = session.get(url, params=params, headers=headers, timeout=20)
                if resp.status_code == 200:
                    return resp.json(), label
            body_snippet = resp.text[:160].replace("\n", " ").strip()
            errors.append(f"{label} -> HTTP {resp.status_code} ({body_snippet})")
            # If auth/subscription/not-found failed, try next route
            if resp.status_code in (401, 403, 404):
                continue
            break
        except requests.RequestException as exc:
            errors.append(f"{label} -> {exc}")

    raise RuntimeError("; ".join(errors))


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
    used_route = ""

    for idx, query in enumerate(queries):
        if idx > 0:
            time.sleep(1.5)  # avoid 1 req/sec burst limit on free plans
        try:
            data, used_route = _query_jsearch(session, api_key, query)
        except Exception as exc:
            errors += 1
            print(f"[WARN] JSearch error ({query}): {exc}")
            continue

        items = data.get("data", []) if isinstance(data, dict) else []
        if isinstance(items, dict):
            # Some v2 responses wrap results inside data.jobs or data.data
            items = items.get("jobs") or items.get("data") or []

        for item in items:
            if not isinstance(item, dict):
                continue
            title = (item.get("job_title") or "").strip()
            url = (item.get("job_apply_link") or item.get("job_google_link") or "").strip()
            if not title or not url or url in seen_urls:
                continue
            seen_urls.add(url)

            loc = (item.get("job_location") or "").strip()
            if not loc:
                parts = [item.get("job_city"), item.get("job_state"), item.get("job_country")]
                loc = ", ".join(str(p) for p in parts if p) or "Bucharest, Romania"

            is_remote = bool(item.get("job_is_remote"))
            publisher = (item.get("job_publisher") or "Google Jobs").strip()

            salary = (item.get("job_salary_string") or "").strip() or None
            if not salary and (item.get("job_min_salary") or item.get("job_max_salary")):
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
        "name": f"jsearch ({used_route})" if used_route else "jsearch (Google Jobs)",
        "kind": "optional_api",
        "status": "ok" if jobs or errors == 0 else "error",
        "fetched": len(jobs),
        "errors": errors,
    }
    return jobs, stat
