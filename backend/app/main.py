from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.automation.applicator import execute_job_application
from app.config import FRONTEND_DIST_DIR, RESUMES_DIR, SCREENSHOTS_DIR
from app.db import Database
from app.engine.matcher import build_tailored_cover_letter
from app.engine.resume_parser import parse_resume_pdf
from app.engine.salary_parser import evaluate_package_status
from app.engine.webhook_parser import parse_flexible_webhook_jobs
from app.models import (
    ApplyRequest,
    CandidateProfile,
    FilterPolicy,
    FlexibleWebhookJobRequest,
    JobCtcOverrideRequest,
    JobSourceCreate,
    JobSourceUpdate,
    ManualJobIngestRequest,
)
from app.pipeline import EventBroker, re_evaluate_all_jobs, sync_all_sources, upsert_raw_jobs
from app.scheduler import AutomationScheduler
from app.sources.google_sheet import RawIngestedJob

db = Database()
broker = EventBroker()
scheduler = AutomationScheduler(db=db, broker=broker)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    scheduler.start()
    try:
        yield
    finally:
        await scheduler.stop()


app = FastAPI(
    title="JobPulse — Fresher (>8 LPA) Job Automation Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def allow_private_network_preflight(request: Request, call_next: Any) -> Any:
    response = await call_next(request)
    if request.headers.get("access-control-request-private-network") == "true":
        response.headers["Access-Control-Allow-Private-Network"] = "true"
    return response

SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/screenshots", StaticFiles(directory=str(SCREENSHOTS_DIR)), name="screenshots")


@app.get("/api/health")
def health() -> dict[str, object]:
    return {"status": "ok", "scheduler_running": scheduler.running}


@app.get("/api/stats")
def get_stats() -> dict[str, object]:
    return db.get_stats(scheduler_running=scheduler.running)


@app.get("/api/profile", response_model=CandidateProfile)
def get_profile() -> CandidateProfile:
    return db.get_profile()


@app.put("/api/profile", response_model=CandidateProfile)
async def update_profile(profile: CandidateProfile) -> CandidateProfile:
    saved = db.save_profile(profile)
    re_evaluate_all_jobs(db)
    db.log_activity("info", "profile", "Updated candidate profile and re-scored all jobs")
    await broker.publish("profile_updated", {"full_name": saved.full_name})
    return saved


@app.post("/api/profile/resume")
async def upload_resume(file: Annotated[UploadFile, File()]) -> dict[str, object]:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF resume files are supported")
    safe_name = Path(file.filename).name
    dest = RESUMES_DIR / safe_name
    content = await file.read()
    if len(content) < 100:
        raise HTTPException(status_code=400, detail="Uploaded PDF file is empty or invalid")
    dest.write_bytes(content)

    parsed = parse_resume_pdf(dest)
    profile = db.get_profile()
    profile.resume_path = str(dest)
    if parsed.get("skills"):
        merged = list(dict.fromkeys([*profile.skills, *list(parsed["skills"])]))  # type: ignore[arg-type]
        profile.skills = merged
    if parsed.get("github_url") and not profile.github_url:
        profile.github_url = str(parsed["github_url"])
    if parsed.get("linkedin_url") and not profile.linkedin_url:
        profile.linkedin_url = str(parsed["linkedin_url"])
    db.save_profile(profile)
    re_evaluate_all_jobs(db)
    db.log_activity("info", "profile", f"Uploaded and parsed resume '{safe_name}'")
    await broker.publish("profile_updated", {"resume": safe_name})
    return {"resume_path": str(dest), "parsed": parsed}


@app.get("/api/policy", response_model=FilterPolicy)
def get_policy() -> FilterPolicy:
    return db.get_policy()


@app.put("/api/policy", response_model=FilterPolicy)
async def update_policy(policy: FilterPolicy) -> FilterPolicy:
    saved = db.save_policy(policy)
    updated_jobs = re_evaluate_all_jobs(db)
    scheduler.reschedule()
    db.log_activity(
        "info",
        "policy",
        f"Updated preferences (min={saved.min_package_lpa:g} LPA, check_every={saved.poll_interval_seconds}s, auto_apply={saved.auto_apply_enabled}); updated {updated_jobs} jobs",
    )
    await broker.publish("policy_updated", saved.model_dump())
    return saved


@app.get("/api/sources")
def list_sources() -> list[dict[str, object]]:
    return [s.model_dump() for s in db.list_sources()]


@app.post("/api/sources")
def create_source(payload: JobSourceCreate) -> dict[str, object]:
    try:
        src = db.create_source(
            name=payload.name,
            source_type=payload.source_type,
            url_or_slug=payload.url_or_slug,
            enabled=payload.enabled,
            notes=payload.notes,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not create source: {exc}") from exc
    db.log_activity("info", "source", f"Added source '{src.name}' ({src.source_type})")
    return src.model_dump()


@app.patch("/api/sources/{source_id}")
def update_source(source_id: int, payload: JobSourceUpdate) -> dict[str, object]:
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    updated = db.update_source(source_id, **updates)
    if not updated:
        raise HTTPException(status_code=404, detail="Source not found")
    return updated.model_dump()


@app.delete("/api/sources/{source_id}")
def delete_source(source_id: int) -> dict[str, bool]:
    deleted = db.delete_source(source_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Source not found")
    return {"deleted": True}


@app.post("/api/sync")
async def trigger_full_sync() -> dict[str, object]:
    summary = await sync_all_sources(db=db, broker=broker)
    policy = db.get_policy()
    if policy.auto_apply_enabled and summary["qualified_new_ids"]:
        scheduler.enqueue_auto_apply(summary["qualified_new_ids"])
        summary["auto_apply_queued"] = True
    return summary


@app.post("/api/sources/{source_id}/sync")
async def trigger_single_source_sync(source_id: int) -> dict[str, object]:
    if not db.get_source(source_id):
        raise HTTPException(status_code=404, detail="Source not found")
    return await sync_all_sources(db=db, broker=broker, source_id=source_id)


@app.get("/api/jobs")
def list_jobs(
    tab: str = Query("qualified"),
    search: str = Query(""),
    source_type: str = Query(""),
    discovery: str = Query(""),
    limit: int = Query(150, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> dict[str, object]:
    items, total = db.list_jobs(
        tab=tab,
        search=search,
        source_type=source_type,
        discovery=discovery,
        limit=limit,
        offset=offset,
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [j.model_dump() for j in items],
    }


@app.get("/api/jobs/{job_id}")
def get_job_detail(job_id: int) -> dict[str, object]:
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    profile = db.get_profile()
    cover_letter = build_tailored_cover_letter(profile, job.company, job.title, job.matched_skills)
    return {
        "job": job.model_dump(),
        "suggested_cover_letter": cover_letter,
    }


@app.post("/api/jobs/ingest")
async def ingest_incoming_job(payload: ManualJobIngestRequest) -> dict[str, object]:
    desc = payload.description
    if payload.skills:
        desc = f"{desc}\nSkills: {', '.join(payload.skills)}".strip()
    raw = RawIngestedJob(
        company=payload.company,
        title=payload.title,
        domain=payload.domain,
        location=payload.location,
        experience_label=payload.experience_label,
        salary_text=payload.salary_text,
        description=desc,
        apply_url=payload.apply_url,
        posted_at=payload.posted_at,
    )
    total, new_cnt, qual_ids = upsert_raw_jobs(
        db=db,
        raw_jobs=[raw],
        source_id=None,
        source_name=payload.source_name,
        source_type="webhook",
        force_new_incoming=True,
    )
    db.log_activity("info", "ingest", f"Incoming job arrived: {payload.company} — {payload.title}")
    arrival_jobs = []
    for jid in qual_ids:
        job_rec = db.get_job(jid)
        if job_rec:
            arrival_jobs.append(
                {
                    "id": job_rec.id,
                    "company": job_rec.company,
                    "title": job_rec.title,
                    "location": job_rec.location,
                    "salary_raw": job_rec.salary_raw,
                    "match_score": job_rec.match_score,
                    "qualified_strict": job_rec.qualified_strict,
                    "source_name": job_rec.source_name,
                }
            )
    await broker.publish(
        "job_arrived",
        {
            "count": len(qual_ids),
            "company": payload.company,
            "title": payload.title,
            "new": new_cnt,
            "qualified_ids": qual_ids,
            "jobs": arrival_jobs
            or [
                {
                    "id": None,
                    "company": payload.company,
                    "title": payload.title,
                    "location": payload.location,
                    "salary_raw": payload.salary_text,
                    "source_name": payload.source_name,
                }
            ],
        },
    )
    policy = db.get_policy()
    auto_apply_queued = False
    if policy.auto_apply_enabled and qual_ids:
        scheduler.enqueue_auto_apply(qual_ids)
        auto_apply_queued = True
    return {
        "processed": total,
        "new": new_cnt,
        "qualified_new_ids": qual_ids,
        "auto_apply_queued": auto_apply_queued,
    }


@app.post("/api/webhooks/incoming")
async def webhook_incoming_job(payload: FlexibleWebhookJobRequest) -> dict[str, object]:
    """Instant event-driven receiver for Gmail alerts, Zapier/n8n/Make, Telegram bots, and bookmarklets."""
    parsed_jobs = parse_flexible_webhook_jobs(payload.model_dump())
    if not parsed_jobs:
        raise HTTPException(
            status_code=400,
            detail="Provide a job URL, raw alert text/email body, or company + title.",
        )

    total, new_cnt, qual_ids = upsert_raw_jobs(
        db=db,
        raw_jobs=parsed_jobs,
        source_id=None,
        source_name=payload.source_name or "Instant Push Webhook",
        source_type="webhook",
        force_new_incoming=True,
    )
    arrived_cards: list[dict[str, object]] = []
    for raw_job in parsed_jobs[:5]:
        items, _ = db.list_jobs(tab="all", search=raw_job.title, source_type="webhook", limit=5)
        match_item = next(
            (i for i in items if i.company.lower() == raw_job.company.lower() and i.title.lower() == raw_job.title.lower()),
            items[0] if items else None,
        )
        if match_item:
            arrived_cards.append(
                {
                    "id": match_item.id,
                    "company": match_item.company,
                    "title": match_item.title,
                    "location": match_item.location,
                    "salary_raw": match_item.salary_raw,
                    "match_score": match_item.match_score,
                    "qualified_strict": match_item.qualified_strict,
                    "source_name": match_item.source_name,
                }
            )
    first = parsed_jobs[0]
    db.log_activity(
        "info",
        "webhook",
        f"Instant arrival ({payload.source_name}): {first.company} — {first.title} ({len(parsed_jobs)} item(s), {len(qual_ids)} ready)",
    )
    await broker.publish(
        "job_arrived",
        {
            "count": max(1, len(arrived_cards)),
            "company": first.company,
            "title": first.title,
            "new": new_cnt,
            "qualified_ids": qual_ids,
            "jobs": arrived_cards
            or [
                {
                    "id": None,
                    "company": first.company,
                    "title": first.title,
                    "location": first.location,
                    "salary_raw": first.salary_text,
                    "source_name": payload.source_name,
                }
            ],
        },
    )
    policy = db.get_policy()
    auto_apply_queued = False
    if policy.auto_apply_enabled and qual_ids:
        scheduler.enqueue_auto_apply(qual_ids)
        auto_apply_queued = True
    return {
        "processed": total,
        "new": new_cnt,
        "qualified_new_ids": qual_ids,
        "arrivals": arrived_cards,
        "auto_apply_queued": auto_apply_queued,
    }


@app.post("/api/jobs/{job_id}/ctc")
async def override_job_ctc(job_id: int, payload: JobCtcOverrideRequest) -> dict[str, object]:
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    hi = payload.salary_max_lpa if payload.salary_max_lpa is not None else payload.salary_min_lpa
    if hi < payload.salary_min_lpa:
        raise HTTPException(status_code=400, detail="salary_max_lpa must be >= salary_min_lpa")
    policy = db.get_policy()
    status = evaluate_package_status(
        payload.salary_min_lpa,
        hi,
        threshold_lpa=policy.min_package_lpa,
        strict_greater_than=policy.strict_greater_than,
    )
    raw = payload.salary_raw or f"{payload.salary_min_lpa:g} - {hi:g} LPA (Verified)"
    with db.connect() as conn:
        conn.execute(
            """
            UPDATE jobs SET
                salary_manual_override = 1,
                salary_min_lpa = ?,
                salary_max_lpa = ?,
                salary_raw = ?,
                salary_currency = 'INR',
                package_status = ?
            WHERE id = ?
            """,
            (payload.salary_min_lpa, hi, raw, status, job_id),
        )
    re_evaluate_all_jobs(db)
    updated = db.get_job(job_id)
    assert updated is not None
    await broker.publish("job_updated", {"job_id": job_id})
    return updated.model_dump()


@app.post("/api/jobs/{job_id}/apply")
async def apply_to_job(job_id: int, payload: ApplyRequest | None = None) -> dict[str, object]:
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    policy = db.get_policy()
    mode = payload.mode if payload and payload.mode else policy.auto_apply_mode
    await broker.publish("apply_started", {"job_id": job.id, "company": job.company, "title": job.title, "mode": mode})
    attempt = await execute_job_application(
        db=db,
        job=job,
        mode=mode,
        custom_cover_letter=payload.custom_cover_letter if payload else None,
    )
    await broker.publish("apply_finished", {"job_id": job.id, "status": attempt.status})
    return attempt.model_dump()


@app.post("/api/jobs/{job_id}/skip")
def skip_job(job_id: int) -> dict[str, object]:
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    with db.connect() as conn:
        conn.execute("UPDATE jobs SET application_status = 'skipped' WHERE id = ?", (job_id,))
    return {"id": job_id, "application_status": "skipped"}


@app.post("/api/automation/run")
async def run_automation_now() -> dict[str, object]:
    return await scheduler.run_auto_apply_cycle()


@app.get("/api/applications")
def list_applications() -> list[dict[str, object]]:
    return [a.model_dump() for a in db.list_applications()]


@app.get("/api/activity")
def list_activity() -> list[dict[str, object]]:
    return db.list_activity()


@app.get("/api/events/stream")
async def event_stream() -> StreamingResponse:
    queue = broker.subscribe()

    async def gen() -> AsyncIterator[str]:
        try:
            yield f"data: {json.dumps({'type': 'connected', 'payload': db.get_stats(scheduler_running=scheduler.running)})}\n\n"
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=20.0)
                    yield f"data: {json.dumps(event)}\n\n"
                except TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            broker.unsubscribe(queue)

    return StreamingResponse(gen(), media_type="text/event-stream")


if FRONTEND_DIST_DIR.exists():
    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str) -> FileResponse:
        if full_path.startswith(("api/", "screenshots/")):
            raise HTTPException(status_code=404, detail="Not found")
        dist_root = FRONTEND_DIST_DIR.resolve()
        candidate = (dist_root / full_path).resolve()
        if full_path and candidate.is_relative_to(dist_root) and candidate.exists() and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(dist_root / "index.html")
