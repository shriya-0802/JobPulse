from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from app.sources.google_sheet import RawIngestedJob

_URL_RE = re.compile(r"https?://[^\s<>\"'()\]\}]+", re.IGNORECASE)
_NOISE_URL_SUBSTRS = (
    "unsubscribe",
    "linkedin.com/comm/jobs/email",
    "fonts.googleapis.com",
    "w3.org",
    "schemas.",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".css",
    ".js",
)
_SALARY_HINT_RE = re.compile(
    r"(?:\b\d+(?:\.\d+)?\s*(?:-|to|\u2013)\s*\d+(?:\.\d+)?\s*(?:LPA|Lakhs?|Lacs?)\b|"
    r"\b\d+(?:\.\d+)?\s*(?:LPA|Lakhs?|Lacs?)\b|"
    r"(?:₹|Rs\.?|INR)\s*[\d,]+(?:\s*(?:-|to|\u2013)\s*(?:₹|Rs\.?|INR)?\s*[\d,]+)?(?:\s*(?:/yr|/year|/month|annum|LPA))?|"
    r"\$\s*[\d,]+(?:k|K)?(?:\s*(?:-|to|\u2013)\s*\$?\s*[\d,]+(?:k|K)?)?(?:\s*(?:/yr|/year|/hr))?)",
    re.IGNORECASE,
)
_CITY_RE = re.compile(
    r"\b(Bengaluru|Bangalore|Hyderabad|Pune|Chennai|Mumbai|Gurugram|Gurgaon|Noida|Delhi|Remote|Hybrid|India)\b",
    re.IGNORECASE,
)


def _extract_candidate_urls(text: str) -> list[str]:
    urls: list[str] = []
    for raw in _URL_RE.findall(text):
        cleaned = raw.rstrip(".,;:!?")
        low = cleaned.lower()
        if any(noise in low for noise in _NOISE_URL_SUBSTRS):
            continue
        if cleaned not in urls:
            urls.append(cleaned)
    return urls


def _split_role_and_company(text: str) -> tuple[str, str]:
    clean = re.sub(r"^(?:new\s+job\s+alert|job\s+alert|fwd|re|urgent\s+hiring)\s*[:\-\u2013|]*\s*", "", text.strip(), flags=re.IGNORECASE)
    clean = re.sub(r"\s+", " ", clean).strip()

    # Pattern: "<Title> at <Company>"
    m_at = re.search(r"^(.{3,90}?)\s+(?:at|@)\s+([A-Z0-9][A-Za-z0-9&.\- ]{1,55})(?:\s*[|(\-\u2013,:]|$)", clean)
    if m_at:
        return m_at.group(1).strip(), m_at.group(2).strip()

    # Pattern: "<Company> is hiring for <Title>"
    m_hire = re.search(r"^([A-Z0-9][A-Za-z0-9&.\- ]{1,55}?)\s+(?:is\s+)?hiring\s+(?:for\s+)?(.{3,90}?)(?:\s*[|(\-\u2013,:]|$)", clean, re.IGNORECASE)
    if m_hire:
        return m_hire.group(2).strip(), m_hire.group(1).strip()

    # Pattern: "<Company> - <Title>" or "<Title> | <Company>"
    for sep in (" — ", " - ", " | "):
        if sep in clean:
            left, right = [x.strip() for x in clean.split(sep, 1)]
            if len(left) >= 2 and len(right) >= 2:
                if any(k in left.lower() for k in ("engineer", "developer", "intern", "analyst", "scientist", "sde")):
                    return left[:110], right[:70]
                return right[:110], left[:70]

    return (clean[:100] or "Software Engineer"), ""


def _guess_company_from_url(url: str) -> str:
    try:
        parsed = urlparse(url)
        host = (parsed.netloc or "").lower().removeprefix("www.")
        parts = [p for p in parsed.path.split("/") if p]
        if any(h in host for h in ("greenhouse.io", "lever.co", "ashbyhq.com")) and parts:
            slug = parts[0] if parts[0] not in ("v1", "boards", "jobs") else (parts[1] if len(parts) > 1 else parts[0])
            return slug.replace("-", " ").title()
        domain_root = host.split(".")[0] if host else "Company"
        if domain_root in ("jobs", "careers", "boards", "apply", "in"):
            domain_root = host.split(".")[1] if len(host.split(".")) > 1 else "Company"
        return domain_root.replace("-", " ").title()
    except Exception:
        return "Incoming Company"


def parse_flexible_webhook_jobs(payload: dict[str, Any]) -> list[RawIngestedJob]:
    raw_items: list[dict[str, Any]] = []
    if isinstance(payload.get("jobs"), list):
        raw_items = [x for x in payload["jobs"] if isinstance(x, dict)]
    else:
        raw_items = [payload]

    results: list[RawIngestedJob] = []
    for item in raw_items:
        raw_text = str(item.get("raw_text") or "").strip()
        subject = str(item.get("subject") or "").strip()
        body = str(item.get("body") or "").strip()
        page_title = str(item.get("page_title") or "").strip()

        combined_text = "\n".join(x for x in [subject, raw_text, body, str(item.get("description") or "")] if x).strip()
        explicit_url = str(item.get("apply_url") or item.get("url") or item.get("link") or "").strip()
        urls = [explicit_url] if explicit_url else _extract_candidate_urls(combined_text)
        if not urls:
            # Allow text-only quick paste when user provides at least company+title
            if not (item.get("company") and item.get("title")):
                continue
            urls = [f"https://jobpulse.local/incoming/{abs(hash(combined_text or str(item))) % 10**9}"]

        explicit_company = str(item.get("company") or item.get("company_name") or "").strip()
        explicit_title = str(item.get("title") or item.get("role") or "").strip()
        headline_line = explicit_title or subject or page_title or (raw_text.splitlines()[0] if raw_text else "")
        guessed_title, guessed_company = _split_role_and_company(headline_line)

        title = explicit_title or guessed_title or "Software Engineer"
        apply_url = urls[0]
        company = explicit_company or guessed_company or _guess_company_from_url(apply_url)

        salary_text = str(item.get("salary_text") or item.get("salary") or "").strip()
        if not salary_text and combined_text:
            m_sal = _SALARY_HINT_RE.search(combined_text)
            if m_sal:
                salary_text = m_sal.group(0).strip()

        location = str(item.get("location") or "").strip()
        if not location and combined_text:
            cities = list(dict.fromkeys(m.group(1).title() for m in _CITY_RE.finditer(combined_text)))
            location = ", ".join(cities[:3]) if cities else "India"
        location = location or "Bengaluru, India"

        skills = item.get("skills")
        skills_line = f"\nSkills: {', '.join(str(s) for s in skills)}" if isinstance(skills, list) and skills else ""
        desc = f"{combined_text}{skills_line}".strip()

        results.append(
            RawIngestedJob(
                company=company,
                title=title,
                domain=str(item.get("domain") or "Software engineering"),
                location=location,
                experience_label=str(item.get("experience_label") or item.get("experience") or "Entry level"),
                salary_text=salary_text,
                description=desc,
                apply_url=apply_url,
                posted_at=str(item.get("posted_at") or "")[:10] or None,
                external_id=str(item.get("id") or apply_url),
            )
        )
    return results
