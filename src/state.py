from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .models import Job, utc_now_iso


DEFAULT_STATE_PATH = Path(__file__).resolve().parent.parent / "data" / "state.json"


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


class StateStore:
    """Persists seen jobs, per-profile notification history, and source throttles."""

    def __init__(self, path: Path | None = None, retention_days: int = 45) -> None:
        self.path = path or DEFAULT_STATE_PATH
        self.retention_days = retention_days
        self.data: dict[str, Any] = {
            "version": 1,
            "last_scan_at": None,
            "bootstrapped_profiles": {},
            "source_last_run": {},
            "jobs": {},
        }
        self.load()

    def load(self) -> None:
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    self.data.update(loaded)
                    self.data.setdefault("bootstrapped_profiles", {})
                    self.data.setdefault("source_last_run", {})
                    self.data.setdefault("jobs", {})
            except json.JSONDecodeError:
                pass

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.prune_old_jobs()
        self.path.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    def is_profile_bootstrapped(self, profile_id: str) -> bool:
        return bool(self.data["bootstrapped_profiles"].get(profile_id))

    def mark_profile_bootstrapped(self, profile_id: str) -> None:
        self.data["bootstrapped_profiles"][profile_id] = utc_now_iso()

    def should_run_throttled_source(self, source_key: str, interval_hours: float) -> bool:
        last = _parse_iso(self.data["source_last_run"].get(source_key))
        if last is None:
            return True
        return datetime.now(timezone.utc) - last >= timedelta(hours=interval_hours)

    def mark_source_run(self, source_key: str) -> None:
        self.data["source_last_run"][source_key] = utc_now_iso()

    def upsert_job(self, job: Job) -> tuple[bool, dict[str, Any]]:
        """Insert or update a matched job in state. Returns (is_brand_new, record)."""
        now = utc_now_iso()
        jobs_map = self.data["jobs"]
        existing = jobs_map.get(job.fingerprint)
        if existing is None:
            record = {
                "id": job.fingerprint,
                "title": job.title,
                "company": job.company,
                "location": job.location,
                "workmode": job.workmode,
                "url": job.url,
                "source": job.source,
                "sources": list(dict.fromkeys(job.sources)),
                "posted_at": job.posted_at,
                "first_seen_at": now,
                "last_seen_at": now,
                "salary": job.salary,
                "tags": job.tags,
                "excerpt": (job.description or "")[:280].strip(),
                "profiles": job.profile_matches,
                "notified_profiles": [],
            }
            jobs_map[job.fingerprint] = record
            job.first_seen_at = now
            return True, record

        # Update mutable metadata while preserving first_seen_at and notified_profiles
        existing["last_seen_at"] = now
        existing["sources"] = list(dict.fromkeys(existing.get("sources", []) + job.sources))
        if job.salary and not existing.get("salary"):
            existing["salary"] = job.salary
        if job.posted_at and not existing.get("posted_at"):
            existing["posted_at"] = job.posted_at
        if job.description and len(job.description) > len(existing.get("excerpt", "")):
            existing["excerpt"] = job.description[:280].strip()
        if job.workmode != "unknown" and existing.get("workmode") == "unknown":
            existing["workmode"] = job.workmode

        merged_profiles = dict(existing.get("profiles", {}))
        merged_profiles.update(job.profile_matches)
        existing["profiles"] = merged_profiles
        job.first_seen_at = existing.get("first_seen_at", now)
        return False, existing

    def is_notified(self, job_id: str, profile_id: str) -> bool:
        rec = self.data["jobs"].get(job_id)
        if not rec:
            return False
        return profile_id in rec.get("notified_profiles", [])

    def mark_notified(self, job_id: str, profile_id: str) -> None:
        rec = self.data["jobs"].get(job_id)
        if not rec:
            return
        notified = rec.setdefault("notified_profiles", [])
        if profile_id not in notified:
            notified.append(profile_id)

    def prune_old_jobs(self) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(days=self.retention_days)
        jobs_map = self.data["jobs"]
        to_delete = []
        for job_id, rec in jobs_map.items():
            last_seen = _parse_iso(rec.get("last_seen_at")) or _parse_iso(rec.get("first_seen_at"))
            if last_seen and last_seen < cutoff:
                to_delete.append(job_id)
        for job_id in to_delete:
            del jobs_map[job_id]
        return len(to_delete)

    def reconcile_profiles(
        self,
        profiles: list[dict[str, Any]],
        evaluate_fn: Any,
    ) -> int:
        """Re-evaluate stored jobs against current profile filters so tightened rules clean the dashboard immediately."""
        jobs_map = self.data["jobs"]
        removed = 0
        to_delete: list[str] = []

        for job_id, rec in jobs_map.items():
            job = Job(
                title=rec.get("title", ""),
                company=rec.get("company", ""),
                location=rec.get("location", ""),
                url=rec.get("url", ""),
                source=rec.get("source", ""),
                workmode=rec.get("workmode", "unknown"),
                description=rec.get("excerpt", ""),
                posted_at=rec.get("posted_at"),
                salary=rec.get("salary"),
                tags=rec.get("tags", []),
                fingerprint=job_id,
                sources=rec.get("sources", []),
            )
            existing_profiles = rec.get("profiles", {})
            for prof in profiles:
                pid = str(prof["id"])
                if pid not in existing_profiles:
                    continue
                res = evaluate_fn(job, prof)
                if not res.matched:
                    del existing_profiles[pid]
            if not existing_profiles:
                to_delete.append(job_id)

        for job_id in to_delete:
            del jobs_map[job_id]
            removed += 1
        return removed

    def active_jobs(self) -> list[dict[str, Any]]:
        records = list(self.data["jobs"].values())
        records.sort(
            key=lambda r: (
                r.get("first_seen_at") or "",
                max((p.get("score", 0) for p in r.get("profiles", {}).values()), default=0),
            ),
            reverse=True,
        )
        return records
