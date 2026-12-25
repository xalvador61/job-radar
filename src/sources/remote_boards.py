from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ..models import Job
from .base import make_session, safe_get_json, strip_html


def _epoch_to_iso(ts: Any) -> str | None:
    if not ts:
        return None
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat().replace("+00:00", "Z")
    except Exception:
        return None


def fetch_remotive() -> tuple[list[Job], dict[str, Any]]:
    session = make_session()
    jobs: list[Job] = []
    try:
        data = safe_get_json(session, "https://remotive.com/api/remote-jobs", params={"limit": 150}, timeout=15)
    except Exception as exc:
        print(f"[WARN] remotive error: {exc}")
        return [], {"name": "remotive.com", "kind": "remote_board", "status": "error", "fetched": 0, "errors": 1}

    for item in data.get("jobs", []):
        title = (item.get("title") or "").strip()
        url = (item.get("url") or "").strip()
        if not title or not url:
            continue
        loc = (item.get("candidate_required_location") or "Worldwide").strip()
        jobs.append(
            Job(
                title=title,
                company=(item.get("company_name") or "Unknown").strip(),
                location=loc,
                url=url,
                source="remotive.com",
                workmode="remote",
                description=strip_html(item.get("description")),
                posted_at=item.get("publication_date"),
                salary=(item.get("salary") or None),
                tags=[str(t) for t in (item.get("tags") or []) if t][:10],
            )
        )
    return jobs, {"name": "remotive.com", "kind": "remote_board", "status": "ok", "fetched": len(jobs), "errors": 0}


def fetch_himalayas() -> tuple[list[Job], dict[str, Any]]:
    session = make_session()
    jobs: list[Job] = []
    try:
        data = safe_get_json(session, "https://himalayas.app/jobs/api", params={"limit": 100}, timeout=15)
    except Exception as exc:
        print(f"[WARN] himalayas error: {exc}")
        return [], {"name": "himalayas.app", "kind": "remote_board", "status": "error", "fetched": 0, "errors": 1}

    for item in data.get("jobs", []):
        title = (item.get("title") or "").strip()
        url = (item.get("applicationLink") or item.get("guid") or "").strip()
        if not title or not url:
            continue
        restrictions = item.get("locationRestrictions") or []
        loc = ", ".join(str(r) for r in restrictions if r) if restrictions else "Worldwide"
        salary = None
        if item.get("minSalary") or item.get("maxSalary"):
            cur = item.get("currency") or ""
            salary = f"{item.get('minSalary') or ''}-{item.get('maxSalary') or ''} {cur}".strip("- ")
        jobs.append(
            Job(
                title=title,
                company=(item.get("companyName") or "Unknown").strip(),
                location=loc,
                url=url,
                source="himalayas.app",
                workmode="remote",
                description=strip_html(item.get("excerpt") or item.get("description")),
                posted_at=_epoch_to_iso(item.get("pubDate")),
                salary=salary,
                tags=[str(c) for c in (item.get("categories") or []) if c][:8],
            )
        )
    return jobs, {"name": "himalayas.app", "kind": "remote_board", "status": "ok", "fetched": len(jobs), "errors": 0}


def fetch_jobicy() -> tuple[list[Job], dict[str, Any]]:
    session = make_session()
    jobs: list[Job] = []
    try:
        data = safe_get_json(session, "https://jobicy.com/api/jobs", params={"count": 100}, timeout=15)
    except Exception as exc:
        print(f"[WARN] jobicy error: {exc}")
        return [], {"name": "jobicy.com", "kind": "remote_board", "status": "error", "fetched": 0, "errors": 1}

    for item in data.get("jobs", []):
        title = (item.get("jobTitle") or "").strip()
        url = (item.get("url") or "").strip()
        if not title or not url:
            continue
        geo = item.get("jobGeo") or "Anywhere"
        if isinstance(geo, list):
            loc = ", ".join(str(g) for g in geo if g)
        else:
            loc = str(geo)
        salary = None
        if item.get("salaryMin") or item.get("salaryMax"):
            cur = item.get("salaryCurrency") or ""
            salary = f"{item.get('salaryMin') or ''}-{item.get('salaryMax') or ''} {cur}".strip("- ")
        jobs.append(
            Job(
                title=title,
                company=(item.get("companyName") or "Unknown").strip(),
                location=loc,
                url=url,
                source="jobicy.com",
                workmode="remote",
                description=strip_html(item.get("jobExcerpt") or item.get("jobDescription")),
                posted_at=item.get("pubDate"),
                salary=salary,
                tags=[str(i) for i in (item.get("jobIndustry") or []) if i][:8],
            )
        )
    return jobs, {"name": "jobicy.com", "kind": "remote_board", "status": "ok", "fetched": len(jobs), "errors": 0}
