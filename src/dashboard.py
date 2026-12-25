from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import utc_now_iso


DEFAULT_DASHBOARD_DATA = Path(__file__).resolve().parent.parent / "docs" / "data" / "jobs.json"


def export_dashboard_data(
    jobs: list[dict[str, Any]],
    profiles: list[dict[str, Any]],
    source_stats: list[dict[str, Any]],
    output_path: Path | None = None,
) -> bool:
    """Write docs/data/jobs.json. Returns True if meaningful job data changed."""
    path = output_path or DEFAULT_DASHBOARD_DATA
    path.parent.mkdir(parents=True, exist_ok=True)

    previous_job_ids: list[str] = []
    if path.exists():
        try:
            prev = json.loads(path.read_text(encoding="utf-8"))
            previous_job_ids = [j.get("id", "") for j in prev.get("jobs", [])]
        except Exception:
            pass

    payload = {
        "generated_at": utc_now_iso(),
        "total_jobs": len(jobs),
        "profiles": [
            {
                "id": p["id"],
                "name": p.get("name", p["id"]),
                "role_groups": [
                    {
                        "id": g.get("id", ""),
                        "label": g.get("label", ""),
                        "emoji": g.get("emoji", "💼"),
                    }
                    for g in p.get("role_groups", [])
                ],
            }
            for p in profiles
        ],
        "sources": source_stats,
        "jobs": [
            {
                "id": rec.get("id", ""),
                "title": rec.get("title", ""),
                "company": rec.get("company", ""),
                "location": rec.get("location", ""),
                "workmode": rec.get("workmode", "unknown"),
                "url": rec.get("url", ""),
                "source": rec.get("source", ""),
                "sources": rec.get("sources", []),
                "posted_at": rec.get("posted_at"),
                "first_seen_at": rec.get("first_seen_at"),
                "salary": rec.get("salary"),
                "tags": rec.get("tags", []),
                "excerpt": rec.get("excerpt", ""),
                "profiles": rec.get("profiles", {}),
            }
            for rec in jobs
        ],
    }

    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    new_job_ids = [j["id"] for j in payload["jobs"]]
    return new_job_ids != previous_job_ids
