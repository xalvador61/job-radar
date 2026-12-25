from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .models import Job, strip_accents


OTHER_SINGLE_COUNTRIES = {
    "united states",
    "usa",
    "u s a",
    "u.s.",
    "u.s.a.",
    "canada",
    "united kingdom",
    "england",
    "scotland",
    "wales",
    "germany",
    "deutschland",
    "france",
    "spain",
    "espana",
    "italy",
    "italia",
    "netherlands",
    "holland",
    "belgium",
    "switzerland",
    "austria",
    "poland",
    "polska",
    "czechia",
    "czech republic",
    "hungary",
    "ireland",
    "sweden",
    "norway",
    "denmark",
    "finland",
    "portugal",
    "greece",
    "turkey",
    "india",
    "australia",
    "new zealand",
    "singapore",
    "japan",
    "south korea",
    "brazil",
    "mexico",
    "argentina",
    "colombia",
    "chile",
    "philippines",
    "israel",
    "south africa",
    "uae",
    "dubai",
    "china",
    "taiwan",
    "hong kong",
    "vietnam",
    "malaysia",
    "indonesia",
    "egypt",
    "nigeria",
    "kenya",
    "latam",
    "apac",
    "americas",
    "north america",
    "latin america",
    "asia pacific",
}

US_STATE_RE = re.compile(
    r",\s*(al|ak|az|ar|ca|co|ct|de|fl|ga|hi|id|il|in|ia|ks|ky|la|me|md|ma|mi|mn|ms|mo|mt|ne|nv|nh|nj|nm|ny|nc|nd|oh|ok|or|pa|ri|sc|sd|tn|tx|ut|vt|va|wa|wv|wi|wy)\b",
    re.IGNORECASE,
)

REMOTE_ONLY_EXCLUSION_PATTERNS = [
    re.compile(r"\b(us|u\.s\.|united states|uk|u\.k\.|united kingdom|canada|germany|france|netherlands|spain|poland)\s+only\b", re.IGNORECASE),
    re.compile(r"\bmust\s+(reside|be\s+located|be\s+based|live)\s+in\s+(the\s+)?(us|u\.s\.|united states|uk|united kingdom|canada|germany|france|netherlands|spain|poland|india)\b", re.IGNORECASE),
    re.compile(r"\bauthorized\s+to\s+work\s+in\s+the\s+(us|u\.s\.|united states|united kingdom|uk|canada)\b", re.IGNORECASE),
]

LANG_CODE_TITLE_RE = re.compile(
    r"(?:[\(\[\-/,\s])(de|fr|nl|it|pl|pt|hu|cs|cz|bg|tr|sv|no|da|fi)(?:[\)\]\-/,]|\s*$)",
    re.IGNORECASE,
)

LANG_CONTEXT_PREFIX = (
    r"(?:fluent|native|proficient|bilingual|speaking|speaker|speakers|required|mandatory|"
    r"knowledge\s+of|proficiency\s+in|command\s+of|skills?\s+in|working\s+level|level\s+[bc][12]|"
    r"[bc][12]\s+level|with|cu|limba|lb\.?|vorbitor\s+de|cunostinte\s+de)"
)
LANG_CONTEXT_SUFFIX = (
    r"(?:speaking|speaker|speakers|required|mandatory|fluent|fluency|proficient|proficiency|"
    r"bilingual|native|language|is\s+a\s+must|is\s+required|level\s+[bc][12]|[bc][12]\b|c1\b|c2\b|b2\b)"
)


@dataclass
class MatchResult:
    matched: bool
    profile_id: str
    score: int = 0
    role_group_id: str = ""
    role_group_label: str = ""
    role_group_emoji: str = ""
    badges: list[str] = field(default_factory=list)
    matched_keywords: list[str] = field(default_factory=list)
    reason: str = ""


def _clean(text: str) -> str:
    return strip_accents(text or "").lower()


def phrase_in_text(phrase: str, text: str) -> bool:
    p = _clean(phrase).strip()
    if not p:
        return False
    pattern = r"(?<!\w)" + re.escape(p) + r"(?!\w)"
    return re.search(pattern, text) is not None


def infer_workmode(job: Job) -> str:
    """Normalize workmode from explicit field, title, location, or description snippet."""
    wm = _clean(job.workmode)
    if wm in {"remote", "hybrid", "on-site"}:
        return wm
    if wm in {"onsite", "on_site", "office", "in-office", "la birou", "la sediu"}:
        return "on-site"

    header = _clean(f"{job.title} {job.location}")
    if re.search(r"\b(hybrid|hibrid)\b", header):
        return "hybrid"
    if re.search(r"\b(remote|work from home|wfh|teleworking|telecommute|anywhere|home[- ]based)\b", header):
        return "remote"
    if re.search(r"\b(on-?site|in[- ]office|la birou|la sediu)\b", header):
        return "on-site"
    return "unknown"


def check_location(job: Job, location_cfg: dict[str, Any], workmode: str) -> tuple[bool, str]:
    loc_text = _clean(job.location)
    title_text = _clean(job.title)
    desc_text = _clean(job.description[:1500])
    combined_loc = f"{loc_text} {title_text}".strip()

    cities = [_clean(c) for c in location_cfg.get("cities", [])]
    include_remote = bool(location_cfg.get("include_remote", True))
    include_hybrid = bool(location_cfg.get("include_hybrid", True))
    allowed_regions = [_clean(r) for r in location_cfg.get("remote_allowed_regions", [])]
    blocked_regions = [_clean(r) for r in location_cfg.get("remote_blocked_regions", [])]

    # 1. Direct city match (e.g., Bucharest / Bucuresti / Ilfov)
    city_match = any(phrase_in_text(city, combined_loc) for city in cities)
    if city_match:
        if workmode == "hybrid" and not include_hybrid:
            return False, "hybrid_disabled"
        return True, "city_match"

    # 2. Remote eligibility check
    is_remote = workmode == "remote" or bool(
        re.search(r"\b(remote|anywhere|worldwide|work from home)\b", combined_loc)
    )
    if not (include_remote and is_remote):
        return False, "location_mismatch"

    # Reject explicit blocked regions in location/title/description
    for blocked in blocked_regions:
        if phrase_in_text(blocked, combined_loc):
            return False, f"blocked_remote_region:{blocked}"
    for rx in REMOTE_ONLY_EXCLUSION_PATTERNS:
        if rx.search(combined_loc) or rx.search(desc_text):
            return False, "blocked_remote_country_clause"

    # Check if location explicitly permits Romania / EMEA / Europe / Worldwide
    region_allowed = any(phrase_in_text(reg, loc_text) for reg in allowed_regions)

    # Reject if location names a specific non-RO country or US state without an allowed broad region
    if not region_allowed:
        if US_STATE_RE.search(job.location or ""):
            return False, "us_state_remote"
        for country in OTHER_SINGLE_COUNTRIES:
            if phrase_in_text(country, loc_text):
                return False, f"other_country_remote:{country}"
        # Allow generic "Remote" (no country restriction) if from Romania sources or global ATS without country lock
        cleaned_loc = re.sub(r"\b(remote|work from home|wfh|telecommute|flexible)\b", "", loc_text)
        cleaned_loc = re.sub(r"[^a-z]+", "", cleaned_loc)
        if not cleaned_loc:
            return True, "generic_remote"
        return False, "unrecognized_remote_location"

    return True, "remote_region_match"


def has_excluded_language(job: Job, excluded_langs: list[str]) -> str | None:
    if not excluded_langs:
        return None
    title_clean = _clean(job.title)
    desc_clean = _clean(job.description)
    tags_clean = _clean(" ".join(job.tags or []))

    # 1. Strict check on title and explicit tags
    for lang in excluded_langs:
        if phrase_in_text(lang, title_clean) or phrase_in_text(lang, tags_clean):
            return lang

    # Also catch short title language markers like "Service Desk (DE)" or "IT Support - FR"
    # Only when excluded_langs actually includes the corresponding language
    code_map = {
        "de": "german",
        "fr": "french",
        "nl": "dutch",
        "it": "italian",
        "pl": "polish",
        "pt": "portuguese",
        "hu": "hungarian",
        "cs": "czech",
        "cz": "czech",
        "bg": "bulgarian",
        "tr": "turkish",
        "sv": "swedish",
        "no": "norwegian",
        "da": "danish",
        "fi": "finnish",
    }
    excl_set = {_clean(x) for x in excluded_langs}
    m = LANG_CODE_TITLE_RE.search(title_clean)
    if m:
        mapped = code_map.get(m.group(1).lower())
        if mapped and mapped in excl_set:
            return mapped

    # 2. Context-aware check on description so "offices in Germany" is NOT falsely excluded
    if desc_clean:
        for lang in excluded_langs:
            lang_clean = _clean(lang)
            if not lang_clean or len(lang_clean) < 4:
                continue
            if not phrase_in_text(lang_clean, desc_clean):
                continue
            esc = re.escape(lang_clean)
            p1 = re.compile(rf"{LANG_CONTEXT_PREFIX}\W+(?:\w+\W+){{0,4}}{esc}(?!\w)")
            p2 = re.compile(rf"(?<!\w){esc}\W+(?:\w+\W+){{0,3}}{LANG_CONTEXT_SUFFIX}")
            if p1.search(desc_clean) or p2.search(desc_clean):
                return lang_clean

    return None


def evaluate_job_for_profile(job: Job, profile: dict[str, Any]) -> MatchResult:
    profile_id = str(profile.get("id", "default"))
    title_clean = _clean(job.title)
    desc_clean = _clean(job.description)
    tags_clean = _clean(" ".join(job.tags or []))
    full_text = f"{title_clean} {tags_clean} {desc_clean}"

    workmode = infer_workmode(job)

    # 1. Location / remote filter
    loc_ok, loc_reason = check_location(job, profile.get("location", {}), workmode)
    if not loc_ok:
        return MatchResult(matched=False, profile_id=profile_id, reason=loc_reason)

    # 2. Language exclusion filter
    lang_cfg = profile.get("languages", {}) or {}
    excl_lang = has_excluded_language(job, lang_cfg.get("exclude", []))
    if excl_lang:
        return MatchResult(matched=False, profile_id=profile_id, reason=f"excluded_language:{excl_lang}")

    # 2.5. Global title exclusions (apply across all role groups)
    global_excl = profile.get("exclude_title", []) or []
    global_hit = next((kw for kw in global_excl if phrase_in_text(kw, title_clean)), None)
    if global_hit:
        return MatchResult(matched=False, profile_id=profile_id, reason=f"excluded_title:{global_hit}")

    # 3. Role group matching (ordered — first matching group wins, e.g. Data Center before IT Support!)
    matched_group: dict[str, Any] | None = None
    matched_role_terms: list[str] = []
    for group in profile.get("role_groups", []):
        includes = group.get("include_title", [])
        excludes = group.get("exclude_title", [])

        hits = [kw for kw in includes if phrase_in_text(kw, title_clean)]
        if not hits:
            continue

        excluded_hit = next((kw for kw in excludes if phrase_in_text(kw, title_clean)), None)
        if excluded_hit:
            # Excluded in this group — continue checking if another group allows it
            continue

        matched_group = group
        matched_role_terms = hits
        break

    if not matched_group:
        return MatchResult(matched=False, profile_id=profile_id, reason="role_mismatch")

    # 4. Score & badges calculation
    score = int(matched_group.get("base_score", 50))
    badges: list[str] = []
    matched_keywords: list[str] = list(matched_role_terms)

    if loc_reason == "city_match":
        score += 10
    elif workmode == "remote":
        score += 5

    # Language bonus (e.g. Spanish -> badge + boost!)
    for bonus in lang_cfg.get("bonus", []):
        kws = bonus.get("keywords", [])
        if any(phrase_in_text(kw, full_text) for kw in kws):
            score += int(bonus.get("boost", 15))
            emoji = bonus.get("emoji", "⭐")
            label = bonus.get("label", "Bonus")
            badges.append(f"{emoji} {label}")

    # Technical boost keywords
    for item in profile.get("boost_keywords", []):
        kw = item.get("keyword", "")
        pts = int(item.get("points", 5))
        if kw and phrase_in_text(kw, full_text):
            score += pts
            if kw not in matched_keywords:
                matched_keywords.append(kw)

    score = max(1, min(100, score))

    return MatchResult(
        matched=True,
        profile_id=profile_id,
        score=score,
        role_group_id=str(matched_group.get("id", "")),
        role_group_label=str(matched_group.get("label", "")),
        role_group_emoji=str(matched_group.get("emoji", "💼")),
        badges=badges,
        matched_keywords=matched_keywords[:8],
        reason=loc_reason,
    )
