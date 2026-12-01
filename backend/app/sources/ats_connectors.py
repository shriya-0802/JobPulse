from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlencode, urlparse

import httpx
from bs4 import BeautifulSoup

from app.config import HTTP_TIMEOUT_SECONDS, USER_AGENT
from app.sources.google_sheet import RawIngestedJob


def _clean_company_label(name: str) -> str:
    cleaned = re.sub(r"\s+careers?\s*\([^)]+\)\s*$", "", name, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+(?:job\s+board|careers?|recruiting|talent)\s*$", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip() or name.strip()


def _normalize_company_name(name: str) -> str:
    clean = re.sub(
        r"\b(?:inc|ltd|limited|llc|pvt|technologies|software|india|corp|job\s+board|careers?|recruiting|talent)\b\.?",
        "",
        name.lower(),
    )
    return re.sub(r"[^a-z0-9]+", "", clean)


def _slug_from_url_or_slug(val: str) -> str:
    val = val.strip()
    if val.startswith(("http://", "https://")):
        parsed = urlparse(val)
        parts = [p for p in parsed.path.split("/") if p]
        return parts[-1] if parts else val
    return val


async def fetch_greenhouse_jobs(slug_or_url: str, source_name: str, client: httpx.AsyncClient) -> list[RawIngestedJob]:
    slug = _slug_from_url_or_slug(slug_or_url)
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
    resp = await client.get(url)
    resp.raise_for_status()
    payload = resp.json()
    company_display = _clean_company_label(source_name) or slug.replace("-", " ").title()
    jobs: list[RawIngestedJob] = []
    for item in payload.get("jobs", []):
        loc = ""
        if isinstance(item.get("location"), dict):
            loc = item["location"].get("name", "") or ""
        departments = item.get("departments") or []
        domain = departments[0].get("name", "Software engineering") if departments and isinstance(departments[0], dict) else "Software engineering"
        raw_co = _clean_company_label(str(item.get("company_name") or company_display))
        jobs.append(
            RawIngestedJob(
                company=raw_co,
                title=item.get("title") or "Untitled Role",
                domain=domain,
                location=loc,
                experience_label="",
                salary_text="",
                description=item.get("content") or "",
                apply_url=item.get("absolute_url") or "",
                posted_at=(item.get("first_published") or item.get("updated_at") or "")[:10] or None,
                external_id=str(item.get("id") or ""),
            )
        )
    return jobs


async def fetch_lever_jobs(slug_or_url: str, source_name: str, client: httpx.AsyncClient) -> list[RawIngestedJob]:
    slug = _slug_from_url_or_slug(slug_or_url)
    url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    resp = await client.get(url)
    resp.raise_for_status()
    payload = resp.json()
    company_display = _clean_company_label(source_name) or slug.replace("-", " ").title()
    jobs: list[RawIngestedJob] = []
    if not isinstance(payload, list):
        return jobs
    for item in payload:
        cats = item.get("categories") or {}
        loc = cats.get("location") or ""
        if not loc and item.get("workplaceType"):
            loc = str(item.get("workplaceType"))
        domain = cats.get("team") or cats.get("department") or "Software engineering"
        sal = item.get("salaryRange") or {}
        salary_text = ""
        if isinstance(sal, dict) and sal.get("min") and sal.get("max"):
            curr = sal.get("currency", "USD")
            salary_text = f"{curr} {sal['min']} - {sal['max']} {sal.get('interval', 'per-year-salary')}"
        desc_parts = [item.get("descriptionPlain") or item.get("description") or ""]
        for lst in item.get("lists") or []:
            if isinstance(lst, dict):
                desc_parts.append(f"{lst.get('text', '')} {lst.get('content', '')}")
        created_ms = item.get("createdAt")
        posted_at = None
        if isinstance(created_ms, (int, float)):
            posted_at = datetime.fromtimestamp(created_ms / 1000.0, tz=UTC).strftime("%Y-%m-%d")
        jobs.append(
            RawIngestedJob(
                company=company_display,
                title=item.get("text") or "Untitled Role",
                domain=domain,
                location=loc,
                experience_label=cats.get("commitment") or "",
                salary_text=salary_text,
                description="\n".join(desc_parts),
                apply_url=item.get("applyUrl") or item.get("hostedUrl") or "",
                posted_at=posted_at,
                external_id=str(item.get("id") or ""),
            )
        )
    return jobs


async def fetch_ashby_jobs(slug_or_url: str, source_name: str, client: httpx.AsyncClient) -> list[RawIngestedJob]:
    slug = _slug_from_url_or_slug(slug_or_url)
    url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true"
    resp = await client.get(url)
    resp.raise_for_status()
    payload = resp.json()
    company_display = _clean_company_label(str(payload.get("organizationName") or source_name)) or slug.replace("-", " ").title()
    jobs: list[RawIngestedJob] = []
    for item in payload.get("jobs", []):
        comp = item.get("compensation") or {}
        sal_text = ""
        if isinstance(comp, dict):
            sal_text = comp.get("compensationTierSummary") or comp.get("scrapeableCompensationSalarySummary") or ""
        loc = item.get("location") or ""
        if item.get("isRemote") and "remote" not in loc.lower():
            loc = f"{loc} (Remote)".strip()
        jobs.append(
            RawIngestedJob(
                company=company_display,
                title=item.get("title") or "Untitled Role",
                domain=item.get("department") or item.get("team") or "Software engineering",
                location=loc,
                experience_label="",
                salary_text=sal_text,
                description=item.get("descriptionHtml") or item.get("descriptionPlain") or "",
                apply_url=item.get("applyUrl") or item.get("jobUrl") or "",
                posted_at=(item.get("publishedAt") or "")[:10] or None,
                external_id=str(item.get("id") or ""),
            )
        )
    return jobs


async def fetch_remotive_jobs(url_or_query: str, client: httpx.AsyncClient) -> list[RawIngestedJob]:
    url = url_or_query if url_or_query.startswith("http") else "https://remotive.com/api/remote-jobs?category=software-development&limit=50"
    resp = await client.get(url)
    resp.raise_for_status()
    payload = resp.json()
    jobs: list[RawIngestedJob] = []
    for item in payload.get("jobs", []):
        jobs.append(
            RawIngestedJob(
                company=item.get("company_name") or "Unknown",
                title=item.get("title") or "Untitled Role",
                domain=item.get("category") or "Software engineering",
                location=item.get("candidate_required_location") or "Remote",
                experience_label="",
                salary_text=item.get("salary") or "",
                description=item.get("description") or "",
                apply_url=item.get("url") or "",
                posted_at=(item.get("publication_date") or "")[:10] or None,
                external_id=str(item.get("id") or ""),
            )
        )
    return jobs


async def fetch_himalayas_jobs(url_or_empty: str, client: httpx.AsyncClient) -> list[RawIngestedJob]:
    url = url_or_empty if url_or_empty.startswith("http") else "https://himalayas.app/jobs/api?limit=50"
    resp = await client.get(url)
    resp.raise_for_status()
    payload = resp.json()
    jobs: list[RawIngestedJob] = []
    for item in payload.get("jobs", []):
        locs = item.get("locationRestrictions") or []
        if not locs:
            loc_str = "Worldwide (Remote)"
        elif any(str(x).strip().lower() == "india" for x in locs):
            loc_str = "India (Remote)"
        else:
            loc_str = ", ".join(str(x) for x in locs[:4])

        min_s = item.get("minSalary")
        max_s = item.get("maxSalary")
        curr = str(item.get("currency") or "USD").upper()
        period = str(item.get("salaryPeriod") or "YEARLY").upper()
        sal_text = ""
        if isinstance(min_s, (int, float)) and min_s > 0:
            hi = max_s if isinstance(max_s, (int, float)) and max_s >= min_s else min_s
            if period == "HOURLY":
                sal_text = f"{curr} {min_s:g} - {hi:g}/hr"
            elif period == "MONTHLY":
                sal_text = f"{curr} {min_s:g} - {hi:g}/month"
            else:
                sal_text = f"{curr} {min_s:g} - {hi:g}/yr"

        seniority_list = item.get("seniority") or []
        exp_label = ", ".join(str(s) for s in seniority_list) if isinstance(seniority_list, list) else str(seniority_list)
        pub_ts = item.get("pubDate")
        posted_at = None
        if isinstance(pub_ts, (int, float)):
            posted_at = datetime.fromtimestamp(pub_ts, tz=UTC).strftime("%Y-%m-%d")

        jobs.append(
            RawIngestedJob(
                company=str(item.get("companyName") or "Unknown"),
                title=str(item.get("title") or "Untitled Role"),
                domain=", ".join(item.get("categories") or []) or "Software engineering",
                location=loc_str,
                experience_label=exp_label,
                salary_text=sal_text,
                description=str(item.get("description") or item.get("excerpt") or ""),
                apply_url=str(item.get("applicationLink") or item.get("guid") or ""),
                posted_at=posted_at,
                external_id=str(item.get("guid") or ""),
            )
        )
    return jobs


async def fetch_arbeitnow_jobs(url_or_empty: str, client: httpx.AsyncClient) -> list[RawIngestedJob]:
    url = url_or_empty if url_or_empty.startswith("http") else "https://www.arbeitnow.com/api/job-board-api"
    resp = await client.get(url)
    resp.raise_for_status()
    payload = resp.json()
    jobs: list[RawIngestedJob] = []
    for item in payload.get("data", []):
        loc = item.get("location") or ""
        if item.get("remote") and "remote" not in loc.lower():
            loc = f"{loc} (Remote)".strip()
        created_ts = item.get("created_at")
        posted_at = None
        if isinstance(created_ts, (int, float)):
            posted_at = datetime.fromtimestamp(created_ts, tz=UTC).strftime("%Y-%m-%d")
        jobs.append(
            RawIngestedJob(
                company=item.get("company_name") or "Unknown",
                title=item.get("title") or "Untitled Role",
                domain=", ".join(item.get("tags") or []) or "Software engineering",
                location=loc,
                experience_label="",
                salary_text="",
                description=item.get("description") or "",
                apply_url=item.get("url") or "",
                posted_at=posted_at,
                external_id=str(item.get("slug") or ""),
            )
        )
    return jobs


async def fetch_json_feed_jobs(url: str, source_name: str, client: httpx.AsyncClient) -> list[RawIngestedJob]:
    resp = await client.get(url)
    resp.raise_for_status()
    payload = resp.json()
    items = payload if isinstance(payload, list) else payload.get("jobs") or payload.get("data") or payload.get("items") or []
    jobs: list[RawIngestedJob] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        jobs.append(
            RawIngestedJob(
                company=str(item.get("company") or item.get("company_name") or source_name),
                title=str(item.get("title") or item.get("role") or "Untitled Role"),
                domain=str(item.get("domain") or item.get("category") or "Software engineering"),
                location=str(item.get("location") or "India / Remote"),
                experience_label=str(item.get("experience") or item.get("experience_label") or ""),
                salary_text=str(item.get("salary") or item.get("salary_text") or item.get("ctc") or ""),
                description=str(item.get("description") or ""),
                apply_url=str(item.get("apply_url") or item.get("url") or ""),
                posted_at=str(item.get("posted_at") or "")[:10] or None,
                external_id=str(item.get("id") or ""),
            )
        )
    return jobs


async def fetch_rss_feed_jobs(url: str, source_name: str, client: httpx.AsyncClient) -> list[RawIngestedJob]:
    resp = await client.get(url)
    resp.raise_for_status()
    root = ET.fromstring(resp.text)
    jobs: list[RawIngestedJob] = []
    for item in root.findall(".//item") + root.findall(".//{http://www.w3.org/2005/Atom}entry"):
        title = (item.findtext("title") or item.findtext("{http://www.w3.org/2005/Atom}title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not link:
            link_el = item.find("{http://www.w3.org/2005/Atom}link")
            if link_el is not None:
                link = link_el.attrib.get("href", "")
        desc = (
            item.findtext("description")
            or item.findtext("{http://www.w3.org/2005/Atom}summary")
            or item.findtext("{http://www.w3.org/2005/Atom}content")
            or ""
        )
        pub = item.findtext("pubDate") or item.findtext("{http://www.w3.org/2005/Atom}updated") or ""
        company = source_name
        if " at " in title:
            parts = title.rsplit(" at ", 1)
            title, company = parts[0].strip(), parts[1].strip()
        elif " - " in title:
            parts = title.split(" - ", 1)
            company, title = parts[0].strip(), parts[1].strip()
        if title and link:
            jobs.append(
                RawIngestedJob(
                    company=company,
                    title=title,
                    domain="Software engineering",
                    location="India / Remote",
                    experience_label="",
                    salary_text="",
                    description=desc,
                    apply_url=link,
                    posted_at=pub[:16] if pub else None,
                    external_id=link,
                )
            )
    return jobs


def parse_jobfound_payload(payload: dict) -> tuple[list[RawIngestedJob], bool]:
    items = payload.get("jobs") or []
    jobs: list[RawIngestedJob] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        company = str(item.get("companyName") or "").strip()
        if not title or not company:
            continue
        slug = str(item.get("slug") or "").strip()
        raw_apply = str(item.get("applyUrl") or "").strip()
        apply_url = raw_apply if raw_apply.startswith(("http://", "https://")) else (
            f"https://jobfound.org/jobs/{slug}" if slug else ""
        )
        if not apply_url:
            continue

        loc_parts = [str(item.get("location") or "").strip(), str(item.get("country") or "").strip()]
        loc = ", ".join(p for p in dict.fromkeys(loc_parts) if p) or "India"
        workplace = str(item.get("workplaceType") or "").strip()
        if workplace and "remote" in workplace.lower() and "remote" not in loc.lower():
            loc = f"{loc} (Remote)"

        exp_raw = str(item.get("experience") or "").strip()
        job_type_raw = str(item.get("jobType") or "").strip()
        if "intern" in job_type_raw.lower():
            exp_label = "Internship"
        elif exp_raw in ("0", "0-0", "0-1", "0-1 years", "Fresher", "Entry level"):
            exp_label = f"Entry level ({exp_raw} years)" if exp_raw else "Entry level (0 years)"
        elif re.fullmatch(r"\d+(?:\s*-\s*\d+)?", exp_raw):
            exp_label = f"{exp_raw} years"
        else:
            exp_label = exp_raw or job_type_raw

        skills_str = str(item.get("skills") or "").strip()
        desc = str(item.get("description") or "").strip()
        if skills_str and skills_str.lower() not in desc.lower():
            desc = f"{desc}\n\nRequired Skills: {skills_str}".strip()

        posted_raw = str(item.get("postedAt") or "").strip()
        jobs.append(
            RawIngestedJob(
                company=company,
                title=title,
                domain=str(item.get("domain") or "Software engineering"),
                location=loc,
                experience_label=exp_label,
                salary_text=str(item.get("salary") or "").strip(),
                description=desc,
                apply_url=apply_url,
                posted_at=posted_raw[:10] or None,
                external_id=str(item.get("$id") or slug or apply_url),
            )
        )
    return jobs, bool(payload.get("hasMore"))


async def fetch_jobfound_jobs(url_or_query: str, client: httpx.AsyncClient) -> list[RawIngestedJob]:
    base_url = url_or_query if url_or_query.startswith("http") else "https://jobfound.org/api/jobs?location=India&limit=50"
    parsed = urlparse(base_url)
    qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
    qs.setdefault("location", "India")
    qs.setdefault("limit", "50")

    all_jobs: list[RawIngestedJob] = []
    seen: set[str] = set()
    for page_num in range(1, 4):
        page_qs = {**qs, "page": str(page_num)}
        page_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}?{urlencode(page_qs)}"
        resp = await client.get(page_url)
        resp.raise_for_status()
        batch, has_more = parse_jobfound_payload(resp.json())
        for j in batch:
            key = f"{j.company.lower()}|{j.title.lower()}|{j.apply_url}"
            if key not in seen:
                seen.add(key)
                all_jobs.append(j)
        if not has_more or not batch:
            break
    return all_jobs


def parse_instahyre_payload(payload: dict) -> list[RawIngestedJob]:
    jobs: list[RawIngestedJob] = []
    for item in payload.get("objects") or []:
        if not isinstance(item, dict):
            continue
        employer = item.get("employer") or {}
        company = str(employer.get("company_name") or "").strip()
        title = str(item.get("candidate_title") or item.get("title") or "").strip()
        if not company or not title:
            continue

        apply_url = str(item.get("sourced_apply_url") or item.get("public_url") or "").strip()
        if apply_url.startswith("/"):
            apply_url = f"https://www.instahyre.com{apply_url}"
        if not apply_url:
            continue

        raw_locs = str(item.get("locations") or "").strip()
        loc_list = [x.strip() for x in raw_locs.split(",") if x.strip()]
        loc = ", ".join(loc_list) if loc_list else "India"
        if "work from home" in loc.lower() and "india" not in loc.lower():
            loc = f"{loc} (Remote India)"

        keywords = [str(k).strip() for k in (item.get("keywords") or []) if str(k).strip()]
        note = str(employer.get("instahyre_note_short") or employer.get("instahyre_note") or "").strip()
        desc_parts = []
        if note:
            desc_parts.append(note)
        if keywords:
            desc_parts.append(f"Skills & Tech Stack: {', '.join(keywords)}")
        if "work from home" in loc.lower():
            desc_parts.append("Remote India / WFH role.")

        raw_full_title = str(item.get("title") or title).lower()
        exp_label = "Internship" if "(internship)" in raw_full_title or "intern" in title.lower() else "Entry level (0 years)"

        jobs.append(
            RawIngestedJob(
                company=company,
                title=title,
                domain="Software engineering",
                location=loc,
                experience_label=exp_label,
                salary_text="",
                description="\n".join(desc_parts),
                apply_url=apply_url,
                posted_at=None,
                external_id=str(item.get("id") or apply_url),
            )
        )
    return jobs


async def fetch_instahyre_jobs(url_or_query: str, client: httpx.AsyncClient) -> list[RawIngestedJob]:
    base_url = url_or_query if url_or_query.startswith("http") else "https://www.instahyre.com/api/v1/job_search?years=0&limit=30"
    parsed = urlparse(base_url)
    qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
    qs.setdefault("years", "0")
    qs.setdefault("limit", "30")

    skill_queries = [qs["skills"]] if "skills" in qs else ["Python", "Java", "React", "Machine Learning", "JavaScript"]
    all_jobs: list[RawIngestedJob] = []
    seen: set[str] = set()
    for skill in skill_queries:
        req_qs = {**qs, "skills": skill}
        req_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}?{urlencode(req_qs)}"
        resp = await client.get(req_url)
        resp.raise_for_status()
        for j in parse_instahyre_payload(resp.json()):
            if j.external_id not in seen:
                seen.add(j.external_id)
                all_jobs.append(j)
    return all_jobs


def parse_unstop_payload(payload: dict) -> list[RawIngestedJob]:
    data = payload.get("data") or {}
    items = data.get("data") or []
    jobs: list[RawIngestedJob] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        org = item.get("organisation") or {}
        company = str(org.get("name") or "").strip()
        title = str(item.get("title") or "").strip()
        pub = str(item.get("public_url") or item.get("seo_url") or "").strip()
        if not company or not title or not pub:
            continue
        apply_url = pub if pub.startswith("http") else f"https://unstop.com/{pub.lstrip('/')}"

        jd = item.get("jobDetail") or {}
        raw_locs = jd.get("locations") or item.get("locations") or []
        locs = [str(x).strip() for x in raw_locs if str(x).strip()] if isinstance(raw_locs, list) else []
        job_mode = str(jd.get("type") or "").lower()
        loc = ", ".join(locs) if locs else ("India (Remote)" if "remote" in job_mode or "wfh" in job_mode else "India")
        if ("remote" in job_mode or "work_from_home" in job_mode) and "remote" not in loc.lower():
            loc = f"{loc} (Remote India)"

        salary_text = ""
        min_sal = jd.get("min_salary")
        max_sal = jd.get("max_salary")
        pay_in = str(jd.get("pay_in") or "annually").lower()
        if not jd.get("not_disclosed") and isinstance(min_sal, (int, float)) and min_sal > 0:
            hi_sal = max_sal if isinstance(max_sal, (int, float)) and max_sal >= min_sal else min_sal
            if pay_in == "monthly" or min_sal < 100000:
                salary_text = f"₹ {int(min_sal):,} - {int(hi_sal):,} /month"
            else:
                salary_text = f"₹ {int(min_sal):,} - {int(hi_sal):,} /year"

        filter_names = [str(f.get("name") or "") for f in (item.get("filters") or []) if isinstance(f, dict)]
        min_exp = jd.get("min_experience")
        has_fresher_filter = any("fresher" in fn.lower() or "student" in fn.lower() for fn in filter_names)
        only_exp_filter = any("experienced" in fn.lower() for fn in filter_names) and not has_fresher_filter
        if isinstance(min_exp, (int, float)) and min_exp >= 1:
            exp_label = f"{int(min_exp)}+ years"
        elif only_exp_filter:
            exp_label = "Experienced Professionals"
        elif "intern" in str(jd.get("timing") or "").lower() or "intern" in title.lower():
            exp_label = "Internship"
        else:
            exp_label = "Entry level (Fresher)"

        req_skills = []
        for sk in item.get("required_skills") or []:
            if isinstance(sk, dict) and sk.get("skill_name"):
                req_skills.append(str(sk["skill_name"]).strip())
            elif isinstance(sk, str) and sk.strip():
                req_skills.append(sk.strip())

        details_html = str(item.get("details") or "")
        details_text = BeautifulSoup(details_html, "html.parser").get_text(" ", strip=True) if "<" in details_html else details_html
        if req_skills:
            details_text = f"{details_text}\n\nRequired Skills: {', '.join(req_skills)}".strip()

        posted = str(item.get("approved_date") or item.get("updated_at") or "")[:10] or None
        jobs.append(
            RawIngestedJob(
                company=company,
                title=title,
                domain="Software engineering",
                location=loc,
                experience_label=exp_label,
                salary_text=salary_text,
                description=details_text,
                apply_url=apply_url,
                posted_at=posted,
                external_id=str(item.get("id") or apply_url),
            )
        )
    return jobs


async def fetch_unstop_jobs(url_or_query: str, client: httpx.AsyncClient) -> list[RawIngestedJob]:
    base_url = (
        url_or_query
        if url_or_query.startswith("http")
        else "https://unstop.com/api/public/opportunity/search-result?opportunity=jobs&per_page=30&usertype=fresher"
    )
    parsed = urlparse(base_url)
    qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
    qs.setdefault("opportunity", "jobs")
    qs.setdefault("per_page", "30")
    qs.setdefault("usertype", "fresher")

    search_terms = [qs["searchTerm"]] if "searchTerm" in qs else ["software engineer", "software developer", "backend", "ai engineer"]
    all_jobs: list[RawIngestedJob] = []
    seen: set[str] = set()
    for term in search_terms:
        req_qs = {**qs, "searchTerm": term}
        req_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}?{urlencode(req_qs)}"
        resp = await client.get(req_url)
        resp.raise_for_status()
        for j in parse_unstop_payload(resp.json()):
            if j.external_id not in seen:
                seen.add(j.external_id)
                all_jobs.append(j)
    return all_jobs


def parse_internshala_html(html: str) -> list[RawIngestedJob]:
    soup = BeautifulSoup(html, "html.parser")
    jobs: list[RawIngestedJob] = []
    for card in soup.select(".individual_internship"):
        title_el = card.select_one(".job-title-href")
        if not title_el:
            continue
        title = title_el.get_text(" ", strip=True)
        href = str(title_el.get("href") or card.get("data-href") or "").strip()
        if not title or not href:
            continue
        apply_url = href if href.startswith("http") else f"https://internshala.com/{href.lstrip('/')}"

        comp_el = card.select_one(".company-name, .company_name p")
        company = comp_el.get_text(" ", strip=True) if comp_el else "Company"

        loc_items = [x.get_text(" ", strip=True) for x in card.select(".locations a") if x.get_text(strip=True)]
        loc = ", ".join(loc_items) if loc_items else "India"
        if "work from home" in loc.lower():
            loc = "Work from home (Remote India)"

        salary_text = ""
        money_el = card.select_one(".ic-16-money")
        if money_el and money_el.parent:
            desktop_span = money_el.parent.select_one(".desktop")
            raw_sal = (desktop_span or money_el.parent).get_text(" ", strip=True)
            m_sal = re.search(
                r"(?:₹|Rs\.?)\s*[\d,]+(?:\s*-\s*(?:₹|Rs\.?)?\s*[\d,]+)?(?:\s*(?:/year|/month|LPA))?",
                raw_sal,
                flags=re.IGNORECASE,
            )
            if m_sal:
                salary_text = re.sub(r"\s+", " ", m_sal.group(0)).strip()

        exp_label = "Entry level (0 years)"
        brief_el = card.select_one(".ic-16-briefcase")
        if brief_el and brief_el.parent:
            raw_exp = brief_el.parent.get_text(" ", strip=True)
            if "no experience" in raw_exp.lower() or "0 year" in raw_exp.lower():
                exp_label = "Entry level (0 years)"
            elif raw_exp:
                exp_label = raw_exp

        skills = [s.get_text(" ", strip=True) for s in card.select(".job_skill") if s.get_text(strip=True)]
        snippet_el = card.select_one(".about_job .text, .internship_other_details_container")
        desc = snippet_el.get_text(" ", strip=True) if snippet_el else ""
        if skills:
            desc = f"{desc}\n\nRequired Skills: {', '.join(skills)}".strip()

        jobs.append(
            RawIngestedJob(
                company=company,
                title=title,
                domain="Software engineering",
                location=loc,
                experience_label=exp_label,
                salary_text=salary_text,
                description=desc,
                apply_url=apply_url,
                posted_at=None,
                external_id=str(card.get("internshipid") or apply_url),
            )
        )
    return jobs


async def fetch_internshala_jobs(url: str, client: httpx.AsyncClient) -> list[RawIngestedJob]:
    target = url if url.startswith("http") else "https://internshala.com/fresher-jobs/software-development-jobs/"
    resp = await client.get(target)
    resp.raise_for_status()
    return parse_internshala_html(resp.text)


async def fetch_source_jobs(
    source_type: str,
    url_or_slug: str,
    source_name: str,
    client: httpx.AsyncClient | None = None,
) -> tuple[list[RawIngestedJob], dict[str, str]]:
    from app.sources.google_sheet import fetch_google_sheet_jobs

    owns_client = client is None
    if client is None:
        client = httpx.AsyncClient(
            timeout=HTTP_TIMEOUT_SECONDS,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        )
    try:
        if source_type == "google_sheet":
            return await fetch_google_sheet_jobs(url_or_slug, client=client)
        if source_type == "greenhouse":
            return await fetch_greenhouse_jobs(url_or_slug, source_name, client), {}
        if source_type == "lever":
            return await fetch_lever_jobs(url_or_slug, source_name, client), {}
        if source_type == "ashby":
            return await fetch_ashby_jobs(url_or_slug, source_name, client), {}
        if source_type == "remotive":
            return await fetch_remotive_jobs(url_or_slug, client), {}
        if source_type == "arbeitnow":
            return await fetch_arbeitnow_jobs(url_or_slug, client), {}
        if source_type == "himalayas":
            return await fetch_himalayas_jobs(url_or_slug, client), {}
        if source_type == "jobfound":
            return await fetch_jobfound_jobs(url_or_slug, client), {}
        if source_type == "instahyre":
            return await fetch_instahyre_jobs(url_or_slug, client), {}
        if source_type == "unstop":
            return await fetch_unstop_jobs(url_or_slug, client), {}
        if source_type == "internshala":
            return await fetch_internshala_jobs(url_or_slug, client), {}
        if source_type == "json_feed":
            return await fetch_json_feed_jobs(url_or_slug, source_name, client), {}
        if source_type == "rss_feed":
            return await fetch_rss_feed_jobs(url_or_slug, source_name, client), {}
        if source_type == "webhook":
            return [], {}
        raise ValueError(f"Unsupported source_type: {source_type}")
    finally:
        if owns_client:
            await client.aclose()


def build_ats_enrichment_index(ats_jobs: list[tuple[str, RawIngestedJob]]) -> dict[str, list[tuple[str, RawIngestedJob]]]:
    index: dict[str, list[tuple[str, RawIngestedJob]]] = {}
    for provider, job in ats_jobs:
        key = _normalize_company_name(job.company)
        index.setdefault(key, []).append((provider, job))
    return index


def match_ats_enrichment(
    company: str,
    title: str,
    index: dict[str, list[tuple[str, RawIngestedJob]]],
) -> tuple[str, RawIngestedJob] | None:
    key = _normalize_company_name(company)
    candidates = index.get(key)
    if not candidates:
        return None
    target_tokens = set(re.findall(r"[a-z0-9]+", title.lower())) - {"the", "and", "for", "of", "in"}
    if not target_tokens:
        return None
    best_score = 0.0
    best_match: tuple[str, RawIngestedJob] | None = None
    for provider, job in candidates:
        cand_tokens = set(re.findall(r"[a-z0-9]+", job.title.lower())) - {"the", "and", "for", "of", "in"}
        if not cand_tokens:
            continue
        inter = len(target_tokens & cand_tokens)
        union = len(target_tokens | cand_tokens)
        score = inter / union
        if job.title.lower().strip() == title.lower().strip():
            score = 1.0
        if score > best_score and score >= 0.45:
            best_score = score
            best_match = (provider, job)
    return best_match
