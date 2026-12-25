from __future__ import annotations

from typing import Any

from ..models import Job
from .base import make_session, safe_get_json


PEVIITOR_SEARCH_URL = "https://api.peviitor.ro/v1/search/"


def fetch_peviitor(queries: list[str], cities: list[str] | None = None) -> tuple[list[Job], dict[str, Any]]:
    """Fetch Romanian jobs from the public open-source peviitor.ro API."""
    session = make_session()
    jobs: list[Job] = []
    seen_urls: set[str] = set()
    errors: list[str] = []

    unique_queries = list(dict.fromkeys(q.strip() for q in queries if q and q.strip()))
    if not unique_queries:
        unique_queries = ["support", "data center", "helpdesk", "service desk", "noc"]

    for query in unique_queries:
        # Query without city lock so we catch both Bucharest and remote-in-Romania listings;
        # our profile filter handles Bucharest + remote eligibility accurately.
        for page in (1, 2):
            try:
                data = safe_get_json(
                    session,
                    PEVIITOR_SEARCH_URL,
                    params={"q": query, "page": page},
                    timeout=12,
                )
            except Exception as exc:
                errors.append(f"q={query}: {exc}")
                break

            docs = data.get("response", {}).get("docs", [])
            if not docs:
                break

            for doc in docs:
                url = (doc.get("url") or "").strip()
                title = (doc.get("title") or "").strip()
                if not url or not title or url in seen_urls:
                    continue
                seen_urls.add(url)

                company = (doc.get("company") or "Unknown").strip()
                raw_cities = doc.get("city") or doc.get("location") or []
                if isinstance(raw_cities, str):
                    raw_cities = [raw_cities]
                loc = ", ".join(str(c).strip() for c in raw_cities if c) or "Romania"

                wm_raw = str(doc.get("workmode") or doc.get("remote") or "").lower()
                if "remote" in wm_raw:
                    workmode = "remote"
                elif "hybrid" in wm_raw or "hibrid" in wm_raw:
                    workmode = "hybrid"
                elif "on-site" in wm_raw or "onsite" in wm_raw:
                    workmode = "on-site"
                else:
                    workmode = "unknown"

                salary = doc.get("salary")
                if salary and isinstance(salary, list):
                    salary = " ".join(str(x) for x in salary if x)
                tags = doc.get("tags") or []
                if isinstance(tags, str):
                    tags = [tags]

                jobs.append(
                    Job(
                        title=title,
                        company=company.title() if company.isupper() else company,
                        location=loc,
                        url=url,
                        source="peviitor.ro",
                        workmode=workmode,
                        posted_at=doc.get("date") or doc.get("vdate"),
                        salary=str(salary).strip() if salary else None,
                        tags=[str(t) for t in tags if t],
                    )
                )

            if len(docs) < 10:
                break

    stat = {
        "name": "peviitor.ro",
        "kind": "public_api",
        "status": "ok" if jobs or not errors else "error",
        "fetched": len(jobs),
        "errors": len(errors),
    }
    return jobs, stat
