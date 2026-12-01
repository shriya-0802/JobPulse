from __future__ import annotations

import asyncio
import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from app.config import HTTP_TIMEOUT_SECONDS, USER_AGENT
from app.db import Database, utc_now_iso
from app.engine.eligibility import evaluate_eligibility
from app.engine.matcher import score_job_against_profile
from app.engine.salary_parser import evaluate_package_status, parse_salary
from app.models import CandidateProfile, FilterPolicy
from app.sources.ats_connectors import (
    build_ats_enrichment_index,
    fetch_source_jobs,
    match_ats_enrichment,
)
from app.sources.google_sheet import RawIngestedJob


class EventBroker:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(q)

    async def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        event = {"type": event_type, "timestamp": utc_now_iso(), "payload": payload}
        dead: list[asyncio.Queue[dict[str, Any]]] = []
        for q in list(self._subscribers):
            try:
                if q.full():
                    q.get_nowait()
                q.put_nowait(event)
            except Exception:
                dead.append(q)
        for q in dead:
            self._subscribers.discard(q)


def compute_fingerprint(company: str, title: str, apply_url: str) -> str:
    norm_co = re.sub(r"[^a-z0-9]+", "", company.lower())
    norm_ti = re.sub(r"[^a-z0-9]+", "", title.lower())
    base_url = apply_url.split("?")[0].split("#")[0].strip().lower()
    raw = f"{norm_co}|{norm_ti}|{base_url}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _is_recently_posted(posted_at: str | None) -> bool:
    if not posted_at:
        return False
    try:
        dt = datetime.strptime(posted_at[:10], "%Y-%m-%d").replace(tzinfo=UTC)
        return (datetime.now(UTC) - dt) <= timedelta(days=4)
    except ValueError:
        return False


def _evaluate_raw_fields(
    profile: CandidateProfile,
    policy: FilterPolicy,
    company: str,
    title: str,
    domain: str,
    location: str,
    experience_label: str,
    salary_text: str,
    description: str,
    has_direct_ats: bool,
    is_new_incoming: bool,
    manual_min_lpa: float | None = None,
    manual_max_lpa: float | None = None,
    manual_salary_raw: str | None = None,
    salary_manual_override: bool = False,
) -> dict[str, Any]:
    elig = evaluate_eligibility(
        title=title,
        description=description,
        location=location,
        domain=domain,
        experience_label=experience_label,
        require_fresher_0_yoe=policy.require_fresher_0_yoe,
        allow_internships=policy.allow_internships,
        require_india_or_remote=policy.require_india_or_remote,
    )

    if salary_manual_override and manual_min_lpa is not None:
        pkg_status = evaluate_package_status(
            manual_min_lpa,
            manual_max_lpa,
            threshold_lpa=policy.min_package_lpa,
            strict_greater_than=policy.strict_greater_than,
        )
        sal_raw = manual_salary_raw or f"{manual_min_lpa:g} LPA (Verified)"
        sal_currency = "INR"
        sal_min = manual_min_lpa
        sal_max = manual_max_lpa if manual_max_lpa is not None else manual_min_lpa
        sal_note = f"User-verified CTC: {sal_min:g} - {sal_max:g} LPA"
    else:
        sal_input = f"{salary_text}\n{title}\n{description}"
        sal = parse_salary(
            sal_input,
            location=location,
            threshold_lpa=policy.min_package_lpa,
            strict_greater_than=policy.strict_greater_than,
        )
        pkg_status = sal.status
        sal_raw = sal.raw
        sal_currency = sal.currency
        sal_min = sal.min_lpa
        sal_max = sal.max_lpa
        sal_note = sal.note

    match = score_job_against_profile(
        profile=profile,
        title=title,
        description=description,
        domain=domain,
        location_eligible=elig.location_eligible,
        fresher_eligible=elig.fresher_eligible,
        domain_eligible=elig.domain_eligible,
        has_direct_ats=has_direct_ats,
        is_new_incoming=is_new_incoming,
    )

    excluded_co = any(c.strip().lower() in company.lower() for c in policy.excluded_companies if c.strip())
    rejection_reasons: list[str] = []
    if excluded_co:
        rejection_reasons.append(f"Company '{company}' is in excluded list")
    if not elig.fresher_eligible:
        rejection_reasons.append(elig.fresher_reason)
    if not elig.location_eligible:
        rejection_reasons.append(elig.location_reason)
    if not elig.domain_eligible:
        rejection_reasons.append(elig.domain_reason)

    pkg_passes = pkg_status == "verified_gt_min" or (
        policy.allow_range_overlap_ctc and pkg_status == "range_overlaps_min"
    )
    if not pkg_passes:
        if pkg_status == "undisclosed":
            if not policy.allow_undisclosed_ctc_auto_apply:
                rejection_reasons.append(f"CTC undisclosed (strict > {policy.min_package_lpa:g} LPA filter)")
        else:
            rejection_reasons.append(sal_note or f"Package does not exceed {policy.min_package_lpa:g} LPA")

    if match.score < policy.min_match_score:
        rejection_reasons.append(f"Profile match score {match.score} < threshold {policy.min_match_score}")

    base_eligible = (not excluded_co) and elig.fresher_eligible and elig.location_eligible and elig.domain_eligible
    qualified_strict = base_eligible and (
        pkg_passes or (pkg_status == "undisclosed" and policy.allow_undisclosed_ctc_auto_apply)
    ) and match.score >= policy.min_match_score

    qualified_undisclosed_review = (
        base_eligible
        and pkg_status in ("undisclosed", "range_overlaps_min")
        and not qualified_strict
        and match.score >= max(45, policy.min_match_score - 10)
    )

    return {
        "job_type": elig.job_type,
        "skills_extracted_json": json.dumps(match.extracted_skills),
        "salary_raw": sal_raw,
        "salary_currency": sal_currency,
        "salary_min_lpa": sal_min,
        "salary_max_lpa": sal_max,
        "package_status": pkg_status,
        "package_note": sal_note,
        "min_yoe_required": elig.min_yoe_required,
        "max_yoe_required": elig.max_yoe_required,
        "fresher_eligible": 1 if elig.fresher_eligible else 0,
        "fresher_reason": elig.fresher_reason,
        "location_eligible": 1 if elig.location_eligible else 0,
        "location_reason": elig.location_reason,
        "domain_eligible": 1 if elig.domain_eligible else 0,
        "domain_reason": elig.domain_reason,
        "match_score": match.score,
        "matched_skills_json": json.dumps(match.matched_skills),
        "missing_skills_json": json.dumps(match.missing_skills),
        "rejection_reasons_json": json.dumps(rejection_reasons),
        "qualified_strict": 1 if qualified_strict else 0,
        "qualified_undisclosed_review": 1 if qualified_undisclosed_review else 0,
    }


def upsert_raw_jobs(
    db: Database,
    raw_jobs: list[RawIngestedJob],
    source_id: int | None,
    source_name: str,
    source_type: str,
    force_new_incoming: bool = False,
    ats_index: dict[str, list[tuple[str, RawIngestedJob]]] | None = None,
) -> tuple[int, int, list[int]]:
    profile = db.get_profile()
    policy = db.get_policy()
    now = utc_now_iso()
    total_processed = 0
    new_count = 0
    qualified_new_ids: list[int] = []

    with db.connect() as conn:
        for raw in raw_jobs:
            if not raw.company.strip() or not raw.title.strip() or not raw.apply_url.strip():
                continue
            total_processed += 1
            fp = compute_fingerprint(raw.company, raw.title, raw.apply_url)

            direct_ats_url: str | None = None
            direct_ats_provider: str | None = None
            description = raw.description
            salary_text = raw.salary_text
            location = raw.location

            if source_type in ("greenhouse", "lever", "ashby"):
                direct_ats_url = raw.apply_url
                direct_ats_provider = source_type
            else:
                low_url = raw.apply_url.lower()
                if "greenhouse.io/" in low_url:
                    direct_ats_url = raw.apply_url
                    direct_ats_provider = "greenhouse"
                elif "jobs.lever.co/" in low_url:
                    direct_ats_url = raw.apply_url
                    direct_ats_provider = "lever"
                elif "jobs.ashbyhq.com/" in low_url:
                    direct_ats_url = raw.apply_url
                    direct_ats_provider = "ashby"
                elif ats_index:
                    matched_ats = match_ats_enrichment(raw.company, raw.title, ats_index)
                    if matched_ats:
                        provider, ats_job = matched_ats
                        direct_ats_url = ats_job.apply_url
                        direct_ats_provider = provider
                        if not description and ats_job.description:
                            description = ats_job.description
                        if not salary_text and ats_job.salary_text:
                            salary_text = ats_job.salary_text
                        if (not location or location == "Bengaluru, India") and ats_job.location:
                            location = ats_job.location

            existing = conn.execute(
                "SELECT id, discovery_status, description, direct_ats_url, salary_manual_override, salary_min_lpa, salary_max_lpa, salary_raw FROM jobs WHERE fingerprint=?",
                (fp,),
            ).fetchone()

            is_new_incoming = existing["discovery_status"] == "new_incoming" if existing else (
                force_new_incoming or _is_recently_posted(raw.posted_at)
            )

            if existing and not description and existing["description"]:
                description = existing["description"]
            if existing and not direct_ats_url and existing["direct_ats_url"]:
                direct_ats_url = existing["direct_ats_url"]

            ev = _evaluate_raw_fields(
                profile=profile,
                policy=policy,
                company=raw.company,
                title=raw.title,
                domain=raw.domain,
                location=location,
                experience_label=raw.experience_label,
                salary_text=salary_text,
                description=description,
                has_direct_ats=bool(direct_ats_url),
                is_new_incoming=is_new_incoming,
                manual_min_lpa=existing["salary_min_lpa"] if existing else None,
                manual_max_lpa=existing["salary_max_lpa"] if existing else None,
                manual_salary_raw=existing["salary_raw"] if existing else None,
                salary_manual_override=bool(existing["salary_manual_override"]) if existing else False,
            )

            if existing:
                conn.execute(
                    """
                    UPDATE jobs SET
                        source_id = COALESCE(?, source_id),
                        domain = CASE WHEN ? != '' THEN ? ELSE domain END,
                        location = CASE WHEN ? != '' THEN ? ELSE location END,
                        experience_label = CASE WHEN ? != '' THEN ? ELSE experience_label END,
                        posted_at = COALESCE(?, posted_at),
                        last_seen_at = ?,
                        apply_url = ?,
                        direct_ats_url = COALESCE(?, direct_ats_url),
                        direct_ats_provider = COALESCE(?, direct_ats_provider),
                        description = CASE WHEN length(?) > length(description) THEN ? ELSE description END,
                        job_type = ?,
                        skills_extracted_json = ?,
                        salary_raw = ?,
                        salary_currency = ?,
                        salary_min_lpa = ?,
                        salary_max_lpa = ?,
                        package_status = ?,
                        package_note = ?,
                        min_yoe_required = ?,
                        max_yoe_required = ?,
                        fresher_eligible = ?,
                        fresher_reason = ?,
                        location_eligible = ?,
                        location_reason = ?,
                        domain_eligible = ?,
                        domain_reason = ?,
                        match_score = ?,
                        matched_skills_json = ?,
                        missing_skills_json = ?,
                        rejection_reasons_json = ?,
                        qualified_strict = ?,
                        qualified_undisclosed_review = ?
                    WHERE id = ?
                    """,
                    (
                        source_id,
                        raw.domain,
                        raw.domain,
                        location,
                        location,
                        raw.experience_label,
                        raw.experience_label,
                        raw.posted_at,
                        now,
                        raw.apply_url,
                        direct_ats_url,
                        direct_ats_provider,
                        description,
                        description,
                        ev["job_type"],
                        ev["skills_extracted_json"],
                        ev["salary_raw"],
                        ev["salary_currency"],
                        ev["salary_min_lpa"],
                        ev["salary_max_lpa"],
                        ev["package_status"],
                        ev["package_note"],
                        ev["min_yoe_required"],
                        ev["max_yoe_required"],
                        ev["fresher_eligible"],
                        ev["fresher_reason"],
                        ev["location_eligible"],
                        ev["location_reason"],
                        ev["domain_eligible"],
                        ev["domain_reason"],
                        ev["match_score"],
                        ev["matched_skills_json"],
                        ev["missing_skills_json"],
                        ev["rejection_reasons_json"],
                        ev["qualified_strict"],
                        ev["qualified_undisclosed_review"],
                        existing["id"],
                    ),
                )
            else:
                new_count += 1
                discovery_status = "new_incoming" if is_new_incoming else "present"
                cur = conn.execute(
                    """
                    INSERT INTO jobs (
                        fingerprint, source_id, source_name, source_type,
                        company, title, domain, location, experience_label,
                        job_type, discovery_status, posted_at, first_seen_at, last_seen_at,
                        apply_url, direct_ats_url, direct_ats_provider, description,
                        skills_extracted_json, salary_raw, salary_currency,
                        salary_min_lpa, salary_max_lpa, salary_manual_override,
                        package_status, package_note, min_yoe_required, max_yoe_required,
                        fresher_eligible, fresher_reason, location_eligible, location_reason,
                        domain_eligible, domain_reason, match_score,
                        matched_skills_json, missing_skills_json, rejection_reasons_json,
                        qualified_strict, qualified_undisclosed_review
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        fp,
                        source_id,
                        source_name,
                        source_type,
                        raw.company.strip(),
                        raw.title.strip(),
                        raw.domain.strip(),
                        location.strip(),
                        raw.experience_label.strip(),
                        ev["job_type"],
                        discovery_status,
                        raw.posted_at,
                        now,
                        now,
                        raw.apply_url.strip(),
                        direct_ats_url,
                        direct_ats_provider,
                        description,
                        ev["skills_extracted_json"],
                        ev["salary_raw"],
                        ev["salary_currency"],
                        ev["salary_min_lpa"],
                        ev["salary_max_lpa"],
                        ev["package_status"],
                        ev["package_note"],
                        ev["min_yoe_required"],
                        ev["max_yoe_required"],
                        ev["fresher_eligible"],
                        ev["fresher_reason"],
                        ev["location_eligible"],
                        ev["location_reason"],
                        ev["domain_eligible"],
                        ev["domain_reason"],
                        ev["match_score"],
                        ev["matched_skills_json"],
                        ev["missing_skills_json"],
                        ev["rejection_reasons_json"],
                        ev["qualified_strict"],
                        ev["qualified_undisclosed_review"],
                    ),
                )
                if ev["qualified_strict"] and cur.lastrowid is not None:
                    qualified_new_ids.append(cur.lastrowid)

    return total_processed, new_count, qualified_new_ids


def re_evaluate_all_jobs(db: Database) -> int:
    profile = db.get_profile()
    policy = db.get_policy()
    updated = 0
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM jobs").fetchall()
        for r in rows:
            ev = _evaluate_raw_fields(
                profile=profile,
                policy=policy,
                company=r["company"],
                title=r["title"],
                domain=r["domain"],
                location=r["location"],
                experience_label=r["experience_label"],
                salary_text=r["salary_raw"],
                description=r["description"],
                has_direct_ats=bool(r["direct_ats_url"]),
                is_new_incoming=r["discovery_status"] == "new_incoming",
                manual_min_lpa=r["salary_min_lpa"],
                manual_max_lpa=r["salary_max_lpa"],
                manual_salary_raw=r["salary_raw"],
                salary_manual_override=bool(r["salary_manual_override"]),
            )
            conn.execute(
                """
                UPDATE jobs SET
                    job_type = ?,
                    skills_extracted_json = ?,
                    salary_raw = ?,
                    salary_currency = ?,
                    salary_min_lpa = ?,
                    salary_max_lpa = ?,
                    package_status = ?,
                    package_note = ?,
                    min_yoe_required = ?,
                    max_yoe_required = ?,
                    fresher_eligible = ?,
                    fresher_reason = ?,
                    location_eligible = ?,
                    location_reason = ?,
                    domain_eligible = ?,
                    domain_reason = ?,
                    match_score = ?,
                    matched_skills_json = ?,
                    missing_skills_json = ?,
                    rejection_reasons_json = ?,
                    qualified_strict = ?,
                    qualified_undisclosed_review = ?
                WHERE id = ?
                """,
                (
                    ev["job_type"],
                    ev["skills_extracted_json"],
                    ev["salary_raw"],
                    ev["salary_currency"],
                    ev["salary_min_lpa"],
                    ev["salary_max_lpa"],
                    ev["package_status"],
                    ev["package_note"],
                    ev["min_yoe_required"],
                    ev["max_yoe_required"],
                    ev["fresher_eligible"],
                    ev["fresher_reason"],
                    ev["location_eligible"],
                    ev["location_reason"],
                    ev["domain_eligible"],
                    ev["domain_reason"],
                    ev["match_score"],
                    ev["matched_skills_json"],
                    ev["missing_skills_json"],
                    ev["rejection_reasons_json"],
                    ev["qualified_strict"],
                    ev["qualified_undisclosed_review"],
                    r["id"],
                ),
            )
            updated += 1
    return updated


async def sync_all_sources(
    db: Database,
    broker: EventBroker,
    source_id: int | None = None,
) -> dict[str, Any]:
    sources = [db.get_source(source_id)] if source_id is not None else [s for s in db.list_sources() if s.enabled]
    sources = [s for s in sources if s is not None]
    await broker.publish("sync_started", {"source_count": len(sources)})
    db.log_activity("info", "sync", f"Starting sync across {len(sources)} source(s)")

    # Fetch ATS boards first so sheet sources can cross-enrich against them
    ordered_sources = sorted(sources, key=lambda s: 1 if s.source_type == "google_sheet" else 0)
    fetched_cache: list[tuple[Any, list[RawIngestedJob], dict[str, str], str | None]] = []
    ats_pool: list[tuple[str, RawIngestedJob]] = []

    async with httpx.AsyncClient(
        timeout=HTTP_TIMEOUT_SECONDS,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        sem = asyncio.Semaphore(5)

        async def _fetch_one(src: Any) -> tuple[Any, list[RawIngestedJob], dict[str, str], str | None]:
            if src.source_type == "webhook":
                return src, [], {}, None
            async with sem:
                try:
                    jobs, meta = await fetch_source_jobs(src.source_type, src.url_or_slug, src.name, client=client)
                    return src, jobs, meta, None
                except Exception as exc:
                    return src, [], {}, str(exc)

        results = await asyncio.gather(*[_fetch_one(s) for s in ordered_sources])
        for src, jobs, meta, err in results:
            fetched_cache.append((src, jobs, meta, err))
            if not err and src.source_type in ("greenhouse", "lever", "ashby"):
                for j in jobs:
                    ats_pool.append((src.source_type, j))

    ats_index = build_ats_enrichment_index(ats_pool)
    total_ingested = 0
    total_new = 0
    errors: list[dict[str, str]] = []
    qualified_new_ids: list[int] = []

    for src, jobs, meta, err in fetched_cache:
        now = utc_now_iso()
        if err:
            db.update_source(
                src.id,
                last_synced_at=now,
                last_status="error",
                last_error=err[:400],
            )
            errors.append({"source": src.name, "error": err})
            db.log_activity("error", "sync", f"Source '{src.name}' failed: {err[:180]}")
            await broker.publish("source_synced", {"source": src.name, "status": "error", "error": err})
            continue

        was_synced_before = src.last_synced_at is not None
        total, new_cnt, new_qual_ids = upsert_raw_jobs(
            db=db,
            raw_jobs=jobs,
            source_id=src.id,
            source_name=src.name,
            source_type=src.source_type,
            force_new_incoming=was_synced_before,
            ats_index=ats_index if src.source_type == "google_sheet" else None,
        )
        total_ingested += total
        total_new += new_cnt
        qualified_new_ids.extend(new_qual_ids)
        db.update_source(
            src.id,
            last_synced_at=now,
            last_status="ok",
            last_error=None,
            last_total_count=total,
            last_new_count=new_cnt,
        )
        db.log_activity(
            "info",
            "sync",
            f"Synced '{src.name}': {total} total, {new_cnt} new ({len(new_qual_ids)} ready to apply)",
            meta,
        )
        await broker.publish(
            "source_synced",
            {"source": src.name, "status": "ok", "total": total, "new": new_cnt, "qualified_new": len(new_qual_ids)},
        )

    new_arrivals: list[dict[str, Any]] = []
    for jid in qualified_new_ids[:5]:
        job = db.get_job(jid)
        if job:
            new_arrivals.append(
                {
                    "id": job.id,
                    "company": job.company,
                    "title": job.title,
                    "location": job.location,
                    "salary_raw": job.salary_raw,
                    "match_score": job.match_score,
                    "qualified_strict": job.qualified_strict,
                    "source_name": job.source_name,
                }
            )
    if new_arrivals:
        await broker.publish("job_arrived", {"count": len(qualified_new_ids), "jobs": new_arrivals})

    summary = {
        "sources_synced": len(fetched_cache),
        "total_processed": total_ingested,
        "new_discovered": total_new,
        "qualified_new_ids": qualified_new_ids,
        "new_arrivals": new_arrivals,
        "errors": errors,
    }
    await broker.publish("sync_completed", summary)
    return summary
