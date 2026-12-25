from __future__ import annotations

from typing import Any

from ..models import Job
from .base import make_session, safe_get_json


DEVJOB_API_URL = "https://devjob.ro/api/jobsLight"


def fetch_devjob() -> tuple[list[Job], dict[str, Any]]:
    """Fetch active Romanian IT jobs (including salaries & remote/hybrid flags) from devjob.ro."""
    session = make_session()
    jobs: list[Job] = []
    errors = 0

    try:
        items = safe_get_json(session, DEVJOB_API_URL, timeout=15)
        if not isinstance(items, list):
            items = []
    except Exception as exc:
        print(f"[WARN] devjob.ro fetch error: {exc}")
        return [], {"name": "devjob.ro", "kind": "public_api", "status": "error", "fetched": 0, "errors": 1}

    for item in items:
        if item.get("isPaused"):
            continue
        title = (item.get("name") or "").strip()
        slug = (item.get("jobUrl") or "").strip()
        if not title or not slug:
            continue

        url = f"https://devjob.ro/jobs/{slug}"
        company = (item.get("company") or "Unknown").strip()
        city = (item.get("actualCity") or item.get("cityCategory") or "Romania").strip()

        remote_type = str(item.get("remoteType") or "").lower()
        workplace = str(item.get("workplace") or "").lower()
        if "remote" in remote_type or "remote" in workplace or "full" in remote_type:
            workmode = "remote"
        elif "hybrid" in remote_type or "hybrid" in workplace:
            workmode = "hybrid"
        elif "office" in workplace or "onsite" in workplace or "on-site" in workplace:
            workmode = "on-site"
        else:
            workmode = "unknown"

        salary = None
        rate_from = item.get("contractRateFrom")
        rate_to = item.get("contractRateTo")
        rate_type = item.get("contractRateType") or ""
        if rate_from or rate_to:
            if rate_from and rate_to:
                salary = f"{rate_from} - {rate_to} {rate_type}".strip()
            else:
                salary = f"{rate_from or rate_to} {rate_type}".strip()

        tags: list[str] = []
        for field in ("technologies", "filterTags"):
            vals = item.get(field) or []
            if isinstance(vals, list):
                tags.extend(str(v) for v in vals if v)
        lang = item.get("language")
        if lang:
            if isinstance(lang, list):
                tags.extend(str(x) for x in lang if x)
            else:
                tags.append(str(lang))

        desc_parts = [
            str(item.get("metaCategory") or ""),
            str(item.get("techCategory") or ""),
            str(item.get("expLevel") or ""),
            " ".join(tags),
        ]

        jobs.append(
            Job(
                title=title,
                company=company,
                location=f"{city}, Romania" if "romania" not in city.lower() else city,
                url=url,
                source="devjob.ro",
                workmode=workmode,
                description=" | ".join(p for p in desc_parts if p),
                posted_at=item.get("activeFrom"),
                salary=salary,
                tags=list(dict.fromkeys(tags))[:12],
            )
        )

    stat = {
        "name": "devjob.ro",
        "kind": "public_api",
        "status": "ok",
        "fetched": len(jobs),
        "errors": errors,
    }
    return jobs, stat
