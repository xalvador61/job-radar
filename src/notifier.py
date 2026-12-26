from __future__ import annotations

import html
import os
import time
from typing import Any

import requests


def _esc(text: str) -> str:
    return html.escape(str(text or ""), quote=True)


def format_job_alert(record: dict[str, Any], profile_id: str) -> str:
    match = record.get("profiles", {}).get(profile_id, {})
    emoji = match.get("role_group_emoji") or "💼"
    group_label = match.get("role_group_label") or "Job"
    score = match.get("score", 0)
    badges = match.get("badges", [])

    title = _esc(record.get("title", "Untitled"))
    company = _esc(record.get("company", "Unknown"))
    location = _esc(record.get("location", "Romania"))
    workmode = record.get("workmode", "unknown")
    wm_label = {
        "on-site": "On-site",
        "hybrid": "Hybrid",
        "remote": "Remote",
    }.get(workmode, "Nespecificat")
    sources = ", ".join(record.get("sources") or [record.get("source", "")])
    url = record.get("url", "")
    salary = record.get("salary")

    lines = [
        f"{emoji} <b>{title}</b>",
        f"🏛 <b>{company}</b>",
        f"📍 {location} · <i>{wm_label}</i>",
        f"🎯 { _esc(group_label) } · Scor: <b>{score}%</b>",
    ]
    if badges:
        lines.append("✨ " + " · ".join(_esc(b) for b in badges))
    if salary:
        lines.append(f"💰 {_esc(salary)}")
    lines.append(f"🔎 Sursa: <code>{_esc(sources)}</code>")
    if url:
        lines.append(f'\n👉 <a href="{_esc(url)}">Aplica acum</a>')
    return "\n".join(lines)


def format_bootstrap_digest(
    records: list[dict[str, Any]],
    profile: dict[str, Any],
    dashboard_url: str = "",
) -> str:
    profile_id = profile["id"]
    profile_name = _esc(profile.get("name", profile_id))
    ranked = sorted(
        records,
        key=lambda r: r.get("profiles", {}).get(profile_id, {}).get("score", 0),
        reverse=True,
    )
    top = ranked[:8]

    lines = [
        f"🚀 <b>Job Radar activat!</b> ({profile_name})",
        f"Am gasit deja <b>{len(records)}</b> joburi potrivite la prima scanare.",
        "De acum vei primi <b>alerta imediata</b> pe Telegram pentru fiecare job nou aparut.\n",
        "<b>Top potriviri actuale:</b>",
    ]
    for idx, rec in enumerate(top, 1):
        match = rec.get("profiles", {}).get(profile_id, {})
        score = match.get("score", 0)
        badges = " ".join(match.get("badges", []))
        badge_str = f" [{_esc(badges)}]" if badges else ""
        title = _esc(rec.get("title", ""))
        company = _esc(rec.get("company", ""))
        url = _esc(rec.get("url", ""))
        lines.append(f'{idx}. <a href="{url}"><b>{title}</b></a> — {company} ({score}%){badge_str}')

    if dashboard_url:
        lines.append(f'\n📊 <a href="{_esc(dashboard_url)}">Deschide Dashboard-ul complet</a>')
    return "\n".join(lines)


class TelegramNotifier:
    def __init__(self, bot_token: str | None = None, dry_run: bool = False) -> None:
        self.bot_token = (bot_token or os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
        self.dry_run = dry_run
        self.session = requests.Session()

    @property
    def configured(self) -> bool:
        return bool(self.bot_token)

    def resolve_bot_token(self, profile: dict[str, Any]) -> str:
        tg_cfg = profile.get("telegram", {}) or {}
        env_name = tg_cfg.get("bot_token_env") or ""
        if env_name:
            per_profile = (os.environ.get(env_name) or "").strip()
            if per_profile:
                return per_profile
        return self.bot_token

    def resolve_chat_id(self, profile: dict[str, Any]) -> str:
        tg_cfg = profile.get("telegram", {}) or {}
        env_name = tg_cfg.get("chat_id_env") or "TELEGRAM_CHAT_ID"
        chat_id = (os.environ.get(env_name) or tg_cfg.get("chat_id") or "").strip()
        return chat_id

    def send_message(
        self,
        chat_id: str,
        html_text: str,
        reply_markup: dict[str, Any] | None = None,
        bot_token: str | None = None,
    ) -> bool:
        token = (bot_token or self.bot_token or "").strip()
        if self.dry_run:
            print(f"[DRY-RUN Telegram -> {chat_id}]\n{html_text}\n---")
            return True
        if not token or not chat_id:
            return False

        endpoint = f"https://api.telegram.org/bot{token}/sendMessage"
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "text": html_text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if reply_markup:
            payload["reply_markup"] = reply_markup

        for attempt in range(3):
            try:
                resp = self.session.post(endpoint, json=payload, timeout=15)
                if resp.status_code == 200:
                    return True
                if resp.status_code == 429:
                    retry_after = 2
                    try:
                        retry_after = int(resp.json().get("parameters", {}).get("retry_after", 2))
                    except Exception:
                        pass
                    time.sleep(min(retry_after + 1, 15))
                    continue
                print(f"[WARN] Telegram HTTP {resp.status_code}: {resp.text[:200]}")
                return False
            except requests.RequestException as exc:
                print(f"[WARN] Telegram request error (attempt {attempt + 1}): {exc}")
                time.sleep(1.5)
        return False

    def send_job_alert(
        self,
        chat_id: str,
        record: dict[str, Any],
        profile_id: str,
        bot_token: str | None = None,
    ) -> bool:
        text = format_job_alert(record, profile_id)
        url = record.get("url", "")
        markup = (
            {"inline_keyboard": [[{"text": "🚀 Aplica acum", "url": url}]]}
            if url.startswith("http")
            else None
        )
        ok = self.send_message(chat_id, text, reply_markup=markup, bot_token=bot_token)
        if ok and not self.dry_run:
            time.sleep(0.4)  # gentle pacing to avoid Telegram flood limits
        return ok
