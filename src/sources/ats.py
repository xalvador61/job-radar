from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from ..models import Job
from .base import make_session, safe_get_json, safe_post_json, strip_html


def _fetch_greenhouse_company(entry: dict[str, Any]) -> list[Job]:
    slug = entry["slug"]
    company = entry.get("name", slug)
    session = make_session()
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
    data = safe_get_json(session, url, params={"content": "true"}, timeout=12)
    jobs: list[Job] = []
    for item in data.get("jobs", []):
        title = (item.get("title") or "").strip()
        job_url = (item.get("absolute_url") or "").strip()
        if not title or not job_url:
            continue
        loc = (item.get("location") or {}).get("name") or ""
        desc = strip_html(item.get("content"))
        jobs.append(
            Job(
                title=title,
                company=company,
                location=loc,
                url=job_url,
                source=f"greenhouse:{slug}",
                description=desc,
                posted_at=item.get("updated_at") or item.get("first_published"),
            )
        )
    return jobs


def _fetch_smartrecruiters_company(entry: dict[str, Any]) -> list[Job]:
    slug = entry["slug"]
    company = entry.get("name", slug)
    country = entry.get("country", "ro")
    session = make_session()
    url = f"https://api.smartrecruiters.com/v1/companies/{slug}/postings"
    params: dict[str, Any] = {"limit": 100}
    if country:
        params["country"] = country
    data = safe_get_json(session, url, params=params, timeout=12)
    jobs: list[Job] = []
    for item in data.get("content", []):
        title = (item.get("name") or "").strip()
        posting_id = item.get("id") or ""
        if not title or not posting_id:
            continue
        loc_obj = item.get("location") or {}
        parts = [loc_obj.get("city"), loc_obj.get("region"), loc_obj.get("country")]
        loc = ", ".join(str(p) for p in parts if p)
        if loc_obj.get("hybrid"):
            wm = "hybrid"
        elif loc_obj.get("remote"):
            wm = "remote"
        else:
            wm = "on-site"
        job_url = f"https://jobs.smartrecruiters.com/{slug}/{posting_id}"
        jobs.append(
            Job(
                title=title,
                company=company,
                location=loc,
                url=job_url,
                source=f"smartrecruiters:{slug}",
                workmode=wm,
                posted_at=item.get("releasedDate"),
            )
        )
    return jobs


def _fetch_ashby_company(entry: dict[str, Any]) -> list[Job]:
    slug = entry["slug"]
    company = entry.get("name", slug)
    session = make_session()
    url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
    data = safe_get_json(session, url, timeout=12)
    jobs: list[Job] = []
    for item in data.get("jobs", []):
        title = (item.get("title") or "").strip()
        job_url = (item.get("jobUrl") or item.get("applyUrl") or "").strip()
        if not title or not job_url:
            continue
        loc = str(item.get("location") or "")
        secondary = item.get("secondaryLocations") or []
        if secondary:
            sec_names = [s.get("location") for s in secondary if isinstance(s, dict) and s.get("location")]
            if sec_names:
                loc = ", ".join([loc, *sec_names]) if loc else ", ".join(sec_names)
        wm_raw = str(item.get("workplaceType") or "").lower()
        if "remote" in wm_raw or item.get("isRemote"):
            wm = "remote"
        elif "hybrid" in wm_raw:
            wm = "hybrid"
        elif "onsite" in wm_raw or "on-site" in wm_raw:
            wm = "on-site"
        else:
            wm = "unknown"
        desc = strip_html(item.get("descriptionPlain") or item.get("descriptionHtml"))
        jobs.append(
            Job(
                title=title,
                company=company,
                location=loc,
                url=job_url,
                source=f"ashby:{slug}",
                workmode=wm,
                description=desc,
                posted_at=item.get("publishedAt"),
            )
        )
    return jobs


def _fetch_workday_company(entry: dict[str, Any]) -> list[Job]:
    host = entry["host"]
    tenant = entry["tenant"]
    site = entry["site"]
    company = entry.get("name", tenant)
    search_text = entry.get("search_text", "Bucharest")
    session = make_session()
    api_url = f"https://{host}/wday/cxs/{tenant}/{site}/jobs"
    jobs: list[Job] = []

    offset = 0
    limit = 20
    for _ in range(5):  # up to 100 postings per company
        payload = {
            "appliedFacets": {},
            "limit": limit,
            "offset": offset,
            "searchText": search_text,
        }
        data = safe_post_json(session, api_url, payload, timeout=12)
        postings = data.get("jobPostings", [])
        if not postings:
            break
        for item in postings:
            title = (item.get("title") or "").strip()
            ext_path = (item.get("externalPath") or "").strip()
            if not title or not ext_path:
                continue
            job_url = f"https://{host}/{site}{ext_path}"
            loc = str(item.get("locationsText") or search_text)
            bullet_fields = item.get("bulletFields") or []
            desc = " | ".join(str(b) for b in bullet_fields if b)
            jobs.append(
                Job(
                    title=title,
                    company=company,
                    location=loc,
                    url=job_url,
                    source=f"workday:{tenant}",
                    description=desc,
                    posted_at=item.get("postedOn"),
                )
            )
        total = int(data.get("total") or 0)
        offset += limit
        if offset >= total or len(postings) < limit:
            break
    return jobs


def _fetch_lever_company(entry: dict[str, Any]) -> list[Job]:
    slug = entry["slug"]
    company = entry.get("name", slug)
    session = make_session()
    url = f"https://api.lever.co/v0/postings/{slug}"
    items = safe_get_json(session, url, params={"mode": "json"}, timeout=12)
    if not isinstance(items, list):
        return []
    jobs: list[Job] = []
    for item in items:
        title = (item.get("text") or "").strip()
        job_url = (item.get("hostedUrl") or "").strip()
        if not title or not job_url:
            continue
        cats = item.get("categories") or {}
        loc = str(cats.get("location") or "")
        wm = str(item.get("workplaceType") or "unknown").lower()
        desc = strip_html(item.get("descriptionPlain") or item.get("description"))
        jobs.append(
            Job(
                title=title,
                company=company,
                location=loc,
                url=job_url,
                source=f"lever:{slug}",
                workmode=wm,
                description=desc,
            )
        )
    return jobs


FETCHERS = {
    "greenhouse": _fetch_greenhouse_company,
    "smartrecruiters": _fetch_smartrecruiters_company,
    "ashby": _fetch_ashby_company,
    "workday": _fetch_workday_company,
    "lever": _fetch_lever_company,
}


def fetch_ats_companies(companies_cfg: dict[str, list[dict[str, Any]]]) -> tuple[list[Job], list[dict[str, Any]]]:
    """Fetch direct career board postings concurrently across configured ATS platforms."""
    all_jobs: list[Job] = []
    stats_by_ats: dict[str, dict[str, Any]] = {}

    tasks: list[tuple[str, dict[str, Any]]] = []
    for ats_name, entries in companies_cfg.items():
        if ats_name not in FETCHERS or not entries:
            continue
        stats_by_ats[ats_name] = {
            "name": f"ATS ({ats_name})",
            "kind": "ats",
            "status": "ok",
            "fetched": 0,
            "companies": len(entries),
            "errors": 0,
        }
        for entry in entries:
            tasks.append((ats_name, entry))

    if not tasks:
        return [], []

    with ThreadPoolExecutor(max_workers=12) as pool:
        future_map = {
            pool.submit(FETCHERS[ats_name], entry): (ats_name, entry.get("name") or entry.get("slug") or entry.get("tenant"))
            for ats_name, entry in tasks
        }
        for future in as_completed(future_map):
            ats_name, label = future_map[future]
            try:
                jobs = future.result()
                all_jobs.extend(jobs)
                stats_by_ats[ats_name]["fetched"] += len(jobs)
            except Exception as exc:
                stats_by_ats[ats_name]["errors"] += 1
                print(f"[WARN] ATS {ats_name}/{label} error: {exc}")

    for st in stats_by_ats.values():
        if st["fetched"] == 0 and st["errors"] > 0:
            st["status"] = "error"
        elif st["errors"] > 0:
            st["status"] = "partial"

    return all_jobs, list(stats_by_ats.values())
