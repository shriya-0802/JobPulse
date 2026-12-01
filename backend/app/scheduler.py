from __future__ import annotations

import asyncio
from typing import Any

from app.automation.applicator import execute_job_application
from app.db import Database
from app.pipeline import EventBroker, sync_all_sources


def _is_login_walled_url(url: str) -> bool:
    low = url.lower()
    return any(
        host in low
        for host in (
            "linkedin.com/jobs/view",
            "in.linkedin.com/jobs/view",
            "naukri.com",
            "irisjobs.live",
            "internshala.com",
            "foundit.in",
        )
    )


class AutomationScheduler:
    def __init__(self, db: Database, broker: EventBroker) -> None:
        self.db = db
        self.broker = broker
        self._task: asyncio.Task[None] | None = None
        self._bg_apply_tasks: set[asyncio.Task[Any]] = set()
        self._stop_event = asyncio.Event()
        self._wake_event = asyncio.Event()
        self._cycle_lock = asyncio.Lock()
        self.running = False

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._wake_event.clear()
            self._task = asyncio.create_task(self._loop(), name="jobpulse-scheduler")
            self.running = True

    def reschedule(self) -> None:
        self._wake_event.set()

    def enqueue_auto_apply(self, job_ids: list[int] | None = None) -> None:
        if not self.running:
            return
        task = asyncio.create_task(self.run_auto_apply_cycle(job_ids=job_ids))
        self._bg_apply_tasks.add(task)
        task.add_done_callback(self._bg_apply_tasks.discard)

    async def stop(self) -> None:
        self.running = False
        self._stop_event.set()
        self._wake_event.set()
        for t in list(self._bg_apply_tasks):
            t.cancel()
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def run_auto_apply_cycle(
        self,
        max_jobs: int | None = None,
        job_ids: list[int] | None = None,
    ) -> dict[str, Any]:
        async with self._cycle_lock:
            policy = self.db.get_policy()
            limit = max_jobs or policy.max_applications_per_cycle
            qualified_jobs, _ = self.db.list_jobs(tab="qualified", limit=250)
            id_set = set(job_ids) if job_ids else None
            pending = [
                j
                for j in qualified_jobs
                if j.application_status in ("not_applied", "queued")
                and (id_set is None or j.id in id_set)
            ]
            # Prioritize open direct ATS / career forms ahead of known login-walled portals
            pending.sort(
                key=lambda j: (
                    1 if (_is_login_walled_url(j.direct_ats_url or j.apply_url)) else 0,
                    0 if j.direct_ats_provider else 1,
                    -j.match_score,
                )
            )
            eligible_queue = pending[:limit]

            results: list[dict[str, Any]] = []
            for job in eligible_queue:
                await self.broker.publish(
                    "apply_started",
                    {"job_id": job.id, "company": job.company, "title": job.title, "mode": policy.auto_apply_mode},
                )
                attempt = await execute_job_application(
                    db=self.db,
                    job=job,
                    mode=policy.auto_apply_mode,
                )
                results.append(
                    {
                        "job_id": job.id,
                        "company": job.company,
                        "title": job.title,
                        "status": attempt.status,
                        "error_message": attempt.error_message,
                    }
                )
                await self.broker.publish(
                    "apply_finished",
                    {
                        "job_id": job.id,
                        "status": attempt.status,
                        "company": job.company,
                        "title": job.title,
                        "error_message": attempt.error_message,
                    },
                )
            return {"processed": len(results), "results": results}

    async def _loop(self) -> None:
        # Initial brief pause so server finishes startup cleanly, then sync if DB has 0 jobs
        await asyncio.sleep(1.5)
        try:
            stats = self.db.get_stats(scheduler_running=self.running)
            if stats["total_jobs"] == 0:
                await sync_all_sources(self.db, self.broker)
        except Exception as exc:
            self.db.log_activity("error", "scheduler", f"Initial startup sync failed: {exc}")

        while not self._stop_event.is_set():
            policy = self.db.get_policy()
            interval = max(30, policy.poll_interval_seconds)
            self._wake_event.clear()
            wait_stop = asyncio.create_task(self._stop_event.wait())
            wait_wake = asyncio.create_task(self._wake_event.wait())
            try:
                done, pending = await asyncio.wait(
                    {wait_stop, wait_wake},
                    timeout=interval,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                for task in pending:
                    task.cancel()
                if self._stop_event.is_set():
                    break
                if wait_wake in done:
                    continue
            except Exception:
                for task in (wait_stop, wait_wake):
                    if not task.done():
                        task.cancel()
                if self._stop_event.is_set():
                    break

            try:
                await sync_all_sources(self.db, self.broker)
                policy = self.db.get_policy()
                if policy.auto_apply_enabled:
                    await self.run_auto_apply_cycle()
            except Exception as exc:
                self.db.log_activity("error", "scheduler", f"Scheduled poll cycle error: {exc}")
