from __future__ import annotations

import argparse
import os
import sys
from typing import Any

from .config_loader import load_companies, load_profiles
from .dashboard import export_dashboard_data
from .filters import evaluate_job_for_profile, infer_workmode
from .models import Job, utc_now_iso
from .notifier import TelegramNotifier, format_bootstrap_digest
from .sources.ats import fetch_ats_companies
from .sources.devjob import fetch_devjob
from .sources.jooble import fetch_jooble
from .sources.jsearch import fetch_jsearch
from .sources.peviitor import fetch_peviitor
from .sources.remote_boards import fetch_himalayas, fetch_jobicy, fetch_remotive
from .state import StateStore


def deduplicate_jobs(raw_jobs: list[Job]) -> list[Job]:
    """Merge duplicate postings across sources while preferring direct ATS apply links."""
    merged: dict[str, Job] = {}

    def _source_priority(src: str) -> int:
        if any(src.startswith(p) for p in ("greenhouse:", "workday:", "smartrecruiters:", "ashby:", "lever:")):
            return 3
        if src in ("devjob.ro", "peviitor.ro"):
            return 2
        return 1

    for job in raw_jobs:
        if not job.title or not job.url:
            continue
        job.workmode = infer_workmode(job)
        existing = merged.get(job.fingerprint)
        if existing is None:
            merged[job.fingerprint] = job
            continue

        for src in job.sources:
            if src not in existing.sources:
                existing.sources.append(src)
        if job.salary and not existing.salary:
            existing.salary = job.salary
        if job.posted_at and not existing.posted_at:
            existing.posted_at = job.posted_at
        if len(job.description) > len(existing.description):
            existing.description = job.description
        if existing.workmode == "unknown" and job.workmode != "unknown":
            existing.workmode = job.workmode
        # Prefer direct ATS link over aggregator redirect when duplicates merge
        if _source_priority(job.source) > _source_priority(existing.source):
            existing.url = job.url
            existing.source = job.source

    return list(merged.values())


def collect_queries(profiles: list[dict[str, Any]]) -> tuple[list[str], list[dict[str, str]], list[str], float]:
    peviitor_q: list[str] = []
    jooble_q: list[dict[str, str]] = []
    jsearch_q: list[str] = []
    jsearch_interval: float | None = None

    for prof in profiles:
        sq = prof.get("search_queries", {}) or {}
        peviitor_q.extend(sq.get("peviitor") or [])
        jooble_q.extend(sq.get("jooble") or [])
        js_cfg = sq.get("jsearch") or {}
        if isinstance(js_cfg, dict):
            jsearch_q.extend(js_cfg.get("queries") or [])
            if js_cfg.get("interval_hours"):
                val = float(js_cfg["interval_hours"])
                jsearch_interval = val if jsearch_interval is None else min(jsearch_interval, val)

    if jsearch_interval is None:
        jsearch_interval = 8.0

    peviitor_q = list(dict.fromkeys(peviitor_q))
    jsearch_q = list(dict.fromkeys(jsearch_q))
    # Deduplicate jooble dicts
    seen_j: set[tuple[str, str]] = set()
    unique_jooble: list[dict[str, str]] = []
    for item in jooble_q:
        key = (item.get("keywords", "").lower(), item.get("location", "").lower())
        if key not in seen_j:
            seen_j.add(key)
            unique_jooble.append(item)

    return peviitor_q, unique_jooble, jsearch_q, jsearch_interval


def run_scan(
    dry_run: bool = False,
    no_notify: bool = False,
    only_profile: str | None = None,
    save_state: bool = True,
) -> int:
    profiles = load_profiles(only_id=only_profile)
    if not profiles:
        print("[ERR] No enabled profiles found in profiles/.")
        return 1

    companies = load_companies()
    state = StateStore()
    notifier = TelegramNotifier(dry_run=dry_run)
    dashboard_url = (os.environ.get("DASHBOARD_URL") or "").strip()

    peviitor_q, jooble_q, jsearch_q, jsearch_interval = collect_queries(profiles)

    raw_jobs: list[Job] = []
    source_stats: list[dict[str, Any]] = []

    print(f"[INFO] Starting Job Radar scan for {len(profiles)} profile(s)...")

    # 1. Romania public sources
    for label, fn in [
        ("peviitor", lambda: fetch_peviitor(peviitor_q)),
        ("devjob", fetch_devjob),
        ("remotive", fetch_remotive),
        ("himalayas", fetch_himalayas),
        ("jobicy", fetch_jobicy),
        ("jooble", lambda: fetch_jooble(jooble_q)),
        ("jsearch", lambda: fetch_jsearch(jsearch_q, state, interval_hours=jsearch_interval)),
    ]:
        jobs, stat = fn()
        raw_jobs.extend(jobs)
        source_stats.append(stat)
        print(f"  - {stat['name']}: {stat['fetched']} raw ({stat['status']})")

    # 2. Direct company ATS boards
    ats_jobs, ats_stats = fetch_ats_companies(companies)
    raw_jobs.extend(ats_jobs)
    source_stats.extend(ats_stats)
    for st in ats_stats:
        print(f"  - {st['name']}: {st['fetched']} raw from {st.get('companies', 0)} companies ({st['status']})")

    deduped = deduplicate_jobs(raw_jobs)
    print(f"[INFO] Total collected: {len(raw_jobs)} raw -> {len(deduped)} unique postings.")

    # 3. Evaluate every unique job against every active profile
    matched_jobs: list[Job] = []
    for job in deduped:
        for prof in profiles:
            res = evaluate_job_for_profile(job, prof)
            if res.matched:
                job.matched_profiles.append(res.profile_id)
                job.profile_matches[res.profile_id] = {
                    "score": res.score,
                    "role_group_id": res.role_group_id,
                    "role_group_label": res.role_group_label,
                    "role_group_emoji": res.role_group_emoji,
                    "badges": res.badges,
                    "matched_keywords": res.matched_keywords,
                    "match_reason": res.reason,
                }
        if job.matched_profiles:
            matched_jobs.append(job)

    new_count = 0
    for job in matched_jobs:
        is_new, _ = state.upsert_job(job)
        if is_new:
            new_count += 1

    reconciled_removed = state.reconcile_profiles(profiles, evaluate_job_for_profile)
    if reconciled_removed:
        print(f"[INFO] Pruned {reconciled_removed} stored job(s) that no longer match updated profile filters.")

    print(f"[INFO] Matched: {len(matched_jobs)} currently open ({new_count} brand-new in state).")

    # 4. Send Telegram notifications per profile (only for un-notified matches!)
    if not no_notify:
        for prof in profiles:
            pid = prof["id"]
            bot_token = notifier.resolve_bot_token(prof)
            chat_id = notifier.resolve_chat_id(prof)
            if not dry_run and (not bot_token or not chat_id):
                tok_env = (prof.get("telegram", {}) or {}).get("bot_token_env") or "TELEGRAM_BOT_TOKEN"
                chat_env = (prof.get("telegram", {}) or {}).get("chat_id_env") or "TELEGRAM_CHAT_ID"
                print(f"[INFO] Telegram skipped for '{pid}' (set {tok_env} and {chat_env}).")
                continue

            unnotified = [
                rec
                for rec in state.active_jobs()
                if pid in rec.get("profiles", {}) and not state.is_notified(rec["id"], pid)
            ]
            if not unnotified:
                continue

            sent_for_profile = 0
            if not state.is_profile_bootstrapped(pid):
                # First Telegram run -> send 1 concise welcome digest instead of flooding 20+ messages
                digest = format_bootstrap_digest(unnotified, prof, dashboard_url=dashboard_url)
                if notifier.send_message(chat_id or "DRY_RUN", digest, bot_token=bot_token):
                    for rec in unnotified:
                        state.mark_notified(rec["id"], pid)
                    state.mark_profile_bootstrapped(pid)
                    sent_for_profile += 1
                    print(f"[INFO] Sent first-run Telegram welcome digest for '{pid}' ({len(unnotified)} jobs indexed).")
            else:
                # Subsequent runs -> immediate individual alerts for every new job!
                max_alerts = int((prof.get("telegram") or {}).get("max_alerts_per_run", 12))
                unnotified.sort(
                    key=lambda r: r.get("profiles", {}).get(pid, {}).get("score", 0),
                    reverse=True,
                )
                to_send = unnotified[:max_alerts]
                overflow = unnotified[max_alerts:]

                for rec in to_send:
                    if notifier.send_job_alert(chat_id or "DRY_RUN", rec, pid, bot_token=bot_token):
                        state.mark_notified(rec["id"], pid)
                        sent_for_profile += 1

                if overflow:
                    extra_msg = (
                        f"➕ Inca <b>{len(overflow)}</b> joburi noi au fost adaugate in Dashboard."
                        + (f'\n📊 <a href="{dashboard_url}">Vezi toate joburile</a>' if dashboard_url else "")
                    )
                    if notifier.send_message(chat_id or "DRY_RUN", extra_msg, bot_token=bot_token):
                        for rec in overflow:
                            state.mark_notified(rec["id"], pid)
                        sent_for_profile += 1

                print(f"[INFO] Sent {sent_for_profile} immediate Telegram alert(s) for '{pid}'.")

    # 5. Persist state & export dashboard JSON
    state.data["last_scan_at"] = utc_now_iso()
    if save_state:
        state.save()
        export_dashboard_data(state.active_jobs(), profiles, source_stats)
        print(f"[INFO] Saved state ({len(state.active_jobs())} active jobs) & updated docs/data/jobs.json.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Job Radar — Bucharest & Remote job discovery bot")
    parser.add_argument("--dry-run", action="store_true", help="Print Telegram messages without calling Telegram API")
    parser.add_argument("--no-notify", action="store_true", help="Skip Telegram notifications completely")
    parser.add_argument("--no-save", action="store_true", help="Do not write state.json or docs/data/jobs.json")
    parser.add_argument("--profile", type=str, default=None, help="Run only a specific profile ID")
    args = parser.parse_args()
    return run_scan(
        dry_run=args.dry_run,
        no_notify=args.no_notify,
        only_profile=args.profile,
        save_state=not args.no_save,
    )


if __name__ == "__main__":
    sys.exit(main())
