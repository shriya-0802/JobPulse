from __future__ import annotations

import json
import logging
import re
import sys
from pathlib import Path
from typing import Any, Literal

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Frame, Page, async_playwright

from app.config import SCREENSHOTS_DIR
from app.db import Database, ensure_default_resume_pdf, utc_now_iso
from app.engine.matcher import build_tailored_cover_letter
from app.models import ApplicationAttempt, CandidateProfile, JobRecord

logger = logging.getLogger(__name__)

_CAPTCHA_SELECTORS = [
    "iframe[src*='recaptcha']",
    "iframe[src*='hcaptcha']",
    "iframe[src*='turnstile']",
    ".g-recaptcha",
    ".h-captcha",
    "[data-sitekey]",
]

_AUTH_TEXT_RE = re.compile(
    r"\b(?:sign\s+in\s+to\s+apply|log\s+in\s+to\s+continue|create\s+an?\s+account\s+to\s+apply|"
    r"open\s+this\s+role\s+in\s+the\s+app|download\s+iris)\b",
    re.IGNORECASE,
)

_CONFIRM_TEXT_RE = re.compile(
    r"\b(?:thank\s+you\s+for\s+applying|application\s+(?:has\s+been\s+)?(?:received|submitted)|"
    r"successfully\s+submitted|we\s+have\s+received\s+your\s+application|your\s+application\s+was\s+submitted)\b",
    re.IGNORECASE,
)

_CONFIRM_URL_RE = re.compile(r"(?:thank[_-]?you|confirmation|submitted|success)", re.IGNORECASE)

_EXPIRED_TEXT_RE = re.compile(
    r"\b(?:page\s+not\s+found|job\s+(?:you\s+were\s+looking\s+for\s+)?(?:could\s+not\s+be\s+found|has\s+expired|is\s+closed)|"
    r"no\s+longer\s+accepting\s+applications|position\s+has\s+been\s+filled)\b",
    re.IGNORECASE,
)


def _split_name(full_name: str) -> tuple[str, str]:
    parts = [p for p in full_name.strip().split() if p]
    if not parts:
        return "Shriya", "Mohanty"
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " ".join(parts[1:])


def _match_field_value(label_text: str, profile: CandidateProfile, cover_letter: str) -> tuple[str, str] | None:
    t = label_text.lower()
    first, last = _split_name(profile.full_name)

    if any(k in t for k in ("first name", "first_name", "fname", "given name")):
        return "first_name", first
    if any(k in t for k in ("last name", "last_name", "lname", "family name", "surname")):
        return "last_name", last
    if any(k in t for k in ("full name", "your name", "applicant name", "name *", "_systemfield_name")) or (
        re.search(r"\bname\b", t)
        and not any(
            other in t
            for other in ("company", "college", "university", "school", "user", "project", "middle")
        )
    ):
        return "full_name", profile.full_name
    if "email" in t:
        return "email", profile.email
    if any(k in t for k in ("phone", "mobile", "telephone", "contact number")):
        return "phone", profile.phone
    if "linkedin" in t:
        return "linkedin", profile.linkedin_url
    if "github" in t and profile.github_url:
        return "github", profile.github_url
    if "leetcode" in t and profile.leetcode_url:
        return "leetcode", profile.leetcode_url
    if any(k in t for k in ("portfolio", "website", "personal url")) and (profile.portfolio_url or profile.github_url):
        return "website", profile.portfolio_url or profile.github_url
    if any(k in t for k in ("college", "university", "school", "institute")):
        return "college", profile.college
    if any(k in t for k in ("degree", "qualification", "education")):
        return "degree", profile.degree
    if any(k in t for k in ("cgpa", "gpa", "percentage")):
        return "cgpa", profile.cgpa
    if any(k in t for k in ("graduation", "passing year", "batch")):
        return "graduation_year", str(profile.graduation_year)
    if any(k in t for k in ("years of experience", "work experience", "total experience", "yoe")):
        return "experience_years", "0"
    if any(k in t for k in ("location", "city", "current location", "address")):
        return "location", profile.location
    if any(k in t for k in ("notice period", "when can you start", "availability", "joining")):
        return "notice_period", profile.notice_period
    if any(k in t for k in ("expected salary", "expected ctc", "salary expectation", "compensation")):
        return "expected_ctc", profile.expected_ctc_lpa
    if any(k in t for k in ("authorized to work", "work authorization", "legally authorized")):
        return "work_authorization", "Yes"
    if any(k in t for k in ("sponsorship", "visa")):
        return "sponsorship", "No" if not profile.requires_sponsorship else "Yes"
    if any(k in t for k in ("relocate", "relocation")):
        return "relocation", "Yes" if profile.willing_to_relocate else "No"
    if any(k in t for k in ("cover letter", "why do you want", "additional information", "summary", "tell us about")):
        return "cover_letter", cover_letter
    for q_key, q_val in profile.custom_qa.items():
        if q_key.strip() and q_key.strip().lower() in t:
            return f"custom:{q_key}", q_val
    return None


async def _detect_captcha(surface: Page | Frame) -> bool:
    for sel in _CAPTCHA_SELECTORS:
        try:
            if await surface.locator(sel).count() > 0:
                return True
        except PlaywrightError as exc:
            logger.debug("CAPTCHA selector probe error (%s): %s", sel, exc)
            continue
    return False


def _resolve_form_surface(page: Page) -> Page | Frame:
    for frame in page.frames:
        f_url = (frame.url or "").lower()
        if frame != page.main_frame and any(
            host in f_url for host in ("greenhouse.io", "jobs.lever.co", "jobs.ashbyhq.com")
        ):
            return frame
    return page


async def _inspect_and_fill_form(
    page: Page | Frame,
    profile: CandidateProfile,
    cover_letter: str,
    resume_path: Path,
) -> tuple[dict[str, str], list[str]]:
    filled: dict[str, str] = {}
    missing_required: list[str] = []

    # 1. File inputs (Resume / CV — upload across non-excluded inputs so Ashby's #_systemfield_resume is also populated)
    file_inputs = page.locator("input[type='file']")
    file_cnt = await file_inputs.count()
    uploads_done = 0
    for idx in range(file_cnt):
        el = file_inputs.nth(idx)
        meta = await el.evaluate(
            """(node) => {
                const id = node.id || '';
                const name = node.name || '';
                const label = id ? document.querySelector(`label[for="${CSS.escape(id)}"]`)?.innerText || '' : '';
                const parentLabel = node.closest('label, [class*="field"]')?.innerText || '';
                return `${label} ${parentLabel} ${name} ${id}`.toLowerCase();
            }"""
        )
        if not any(bad in meta for bad in ("cover", "transcript", "photo")) or "resume" in meta or "cv" in meta:
            try:
                await el.set_input_files(str(resume_path))
                filled["resume_pdf"] = resume_path.name
                uploads_done += 1
                if uploads_done >= 2:
                    break
            except PlaywrightError as exc:
                logger.debug("Skipping file input %d: %s", idx, exc)

    # 2. Text, email, tel, url, number, textarea inputs
    controls = page.locator("input:not([type='hidden']):not([type='file']):not([type='submit']):not([type='button']):not([type='checkbox']):not([type='radio']), textarea")
    cnt = await controls.count()
    for idx in range(min(cnt, 80)):
        el = controls.nth(idx)
        try:
            if not await el.is_visible():
                continue
            info = await el.evaluate(
                """(node) => {
                    const id = node.id || '';
                    const lbl = id ? document.querySelector(`label[for="${CSS.escape(id)}"]`)?.innerText || '' : '';
                    const wrapLbl = node.closest('label, .field, .application-question, .form-group, [class*="fieldEntry"]')?.innerText || '';
                    const aria = node.getAttribute('aria-label') || '';
                    const ph = node.getAttribute('placeholder') || '';
                    const name = node.getAttribute('name') || '';
                    const req = node.hasAttribute('required') || node.getAttribute('aria-required') === 'true';
                    return {
                        text: `${lbl} ${aria} ${ph} ${name} ${id} ${wrapLbl.slice(0, 140)}`,
                        shortLabel: (lbl || aria || ph || name || id || 'field').trim().slice(0, 80),
                        required: req,
                        val: node.value || '',
                    };
                }"""
            )
            if "g-recaptcha" in info["text"].lower():
                continue
            matched = _match_field_value(info["text"], profile, cover_letter)
            if matched:
                key, value = matched
                if value and not info["val"]:
                    await el.fill(value)
                    filled[key] = value[:120]
            elif info["required"] and not info["val"]:
                missing_required.append(info["shortLabel"])
        except PlaywrightError as exc:
            logger.debug("Skipping text control %d: %s", idx, exc)
            continue

    # 3. Select controls
    selects = page.locator("select")
    scnt = await selects.count()
    for idx in range(min(scnt, 30)):
        el = selects.nth(idx)
        try:
            if not await el.is_visible():
                continue
            info = await el.evaluate(
                """(node) => {
                    const id = node.id || '';
                    const lbl = id ? document.querySelector(`label[for="${CSS.escape(id)}"]`)?.innerText || '' : '';
                    const aria = node.getAttribute('aria-label') || '';
                    const name = node.getAttribute('name') || '';
                    const req = node.hasAttribute('required') || node.getAttribute('aria-required') === 'true';
                    const opts = Array.from(node.options).map(o => ({value: o.value, text: (o.text || '').trim()}));
                    return { text: `${lbl} ${aria} ${name} ${id}`, shortLabel: (lbl || aria || name || id || 'select').trim(), required: req, value: node.value, opts };
                }"""
            )
            matched = _match_field_value(info["text"], profile, cover_letter)
            if matched:
                key, desired = matched
                desired_l = desired.lower()
                picked = None
                for opt in info["opts"]:
                    if opt["value"] and (desired_l in opt["text"].lower() or opt["text"].lower() == desired_l):
                        picked = opt["value"]
                        break
                if picked:
                    await el.select_option(picked)
                    filled[key] = desired
                elif info["required"] and not info["value"]:
                    missing_required.append(info["shortLabel"])
            elif info["required"] and not info["value"]:
                missing_required.append(info["shortLabel"])
        except PlaywrightError as exc:
            logger.debug("Skipping select control %d: %s", idx, exc)
            continue

    # 4. Consent / privacy checkboxes & standard yes/no radio questions
    checkboxes = page.locator("input[type='checkbox']")
    ccnt = await checkboxes.count()
    for idx in range(min(ccnt, 20)):
        cb = checkboxes.nth(idx)
        try:
            if not await cb.is_visible() or await cb.is_checked():
                continue
            cb_meta = await cb.evaluate(
                """(node) => {
                    const id = node.id || '';
                    const lbl = id ? document.querySelector(`label[for="${CSS.escape(id)}"]`)?.innerText || '' : '';
                    const wrap = node.closest('label, .field, [class*="field"], div')?.innerText || '';
                    return `${lbl} ${node.getAttribute('name') || ''} ${wrap.slice(0, 140)}`.toLowerCase();
                }"""
            )
            if any(w in cb_meta for w in ("agree", "consent", "privacy", "policy", "terms", "acknowledge", "certify")):
                await cb.check()
                filled["privacy_consent"] = "Accepted"
        except PlaywrightError as exc:
            logger.debug("Skipping checkbox %d: %s", idx, exc)

    radios = page.locator("input[type='radio']")
    rcnt = await radios.count()
    handled_radio_groups: set[str] = set()
    for idx in range(min(rcnt, 30)):
        rb = radios.nth(idx)
        try:
            r_info = await rb.evaluate(
                """(node) => {
                    const name = node.getAttribute('name') || node.id || '';
                    const id = node.id || '';
                    const ownLbl = id ? document.querySelector(`label[for="${CSS.escape(id)}"]`)?.innerText || '' : '';
                    const groupBox = node.closest('fieldset, .field, [class*="fieldEntry"], [role="radiogroup"]')?.innerText || '';
                    return { name, ownLbl: ownLbl.trim(), groupText: groupBox.slice(0, 220) };
                }"""
            )
            if not r_info["name"] or r_info["name"] in handled_radio_groups:
                continue
            matched = _match_field_value(r_info["groupText"], profile, cover_letter)
            if matched:
                key, desired = matched
                if desired.lower() == r_info["ownLbl"].lower() and await rb.is_visible():
                    await rb.check()
                    filled[key] = desired
                    handled_radio_groups.add(r_info["name"])
        except PlaywrightError as exc:
            logger.debug("Skipping radio %d: %s", idx, exc)

    return filled, missing_required


async def execute_job_application(
    db: Database,
    job: JobRecord,
    mode: Literal["stage_review", "live_submit"] = "stage_review",
    custom_cover_letter: str | None = None,
) -> ApplicationAttempt:
    profile = db.get_profile()
    resume_path = Path(profile.resume_path) if profile.resume_path else ensure_default_resume_pdf(profile)
    if not resume_path.exists():
        resume_path = ensure_default_resume_pdf(profile)

    cover_letter = custom_cover_letter or build_tailored_cover_letter(
        profile=profile,
        company=job.company,
        title=job.title,
        matched_skills=job.matched_skills,
    )
    target_url = job.direct_ats_url or job.apply_url
    now = utc_now_iso()

    with db.connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO applications (job_id, company, title, mode, status, target_url, cover_letter, created_at)
            VALUES (?, ?, ?, ?, 'running', ?, ?, ?)
            """,
            (job.id, job.company, job.title, mode, target_url, cover_letter, now),
        )
        attempt_id = cur.lastrowid
        assert attempt_id is not None

    screenshot_name = f"job_{job.id}_attempt_{attempt_id}.png"
    screenshot_file = SCREENSHOTS_DIR / screenshot_name
    screenshot_url = f"/screenshots/{screenshot_name}"

    status = "staged"
    filled_fields: dict[str, Any] = {}
    missing_required: list[str] = []
    captcha_detected = False
    login_required = False
    error_message: str | None = None
    final_screenshot: str | None = None

    try:
        # Check if URL is an Iris mobile-app landing page without direct ATS resolution
        if "irisjobs.live" in target_url.lower() and not job.direct_ats_url:
            status = "needs_human_action"
            login_required = True
            error_message = (
                "Google Sheet link redirects to Iris mobile app sign-up. "
                "Add this company's Greenhouse/Lever/Ashby board or paste its direct career apply link to auto-fill in browser."
            )
        else:
            launch_args = ["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"] if sys.platform.startswith("linux") else []
            async with async_playwright() as pw:
                if sys.platform.startswith("linux"):
                    browser = await pw.chromium.launch(headless=True, args=launch_args)
                else:
                    try:
                        browser = await pw.chromium.launch(channel="chrome", headless=True, args=launch_args)
                    except Exception:
                        browser = await pw.chromium.launch(headless=True, args=launch_args)
                context = await browser.new_context(viewport={"width": 1280, "height": 900})
                page = await context.new_page()
                try:
                    await page.goto(target_url, wait_until="domcontentloaded", timeout=25000)
                    await page.wait_for_timeout(1200)

                    # For Lever postings, /apply hosts the actual form
                    if "jobs.lever.co" in page.url and not page.url.rstrip("/").endswith("/apply"):
                        apply_btn = page.locator("a:has-text('Apply for this job'), a.postings-btn").first
                        if await apply_btn.count() > 0:
                            await apply_btn.click()
                            await page.wait_for_timeout(1200)

                    # For Ashby postings, "Apply for this Job" opens the /application view
                    if "ashbyhq.com" in page.url and not page.url.rstrip("/").endswith("/application"):
                        ashby_btn = page.locator("a:has-text('Apply for this'), button:has-text('Apply for this')").first
                        if await ashby_btn.count() > 0:
                            await ashby_btn.click()
                            await page.wait_for_timeout(1500)

                    # For Greenhouse pages with separate "Apply" anchor/button or embedded iframe
                    surface = _resolve_form_surface(page)
                    if "greenhouse.io" in page.url and await surface.locator("input[type='file'], #application_form, form").count() == 0:
                        apply_btn = page.locator("a:has-text('Apply'), button:has-text('Apply')").first
                        if await apply_btn.count() > 0:
                            await apply_btn.click()
                            await page.wait_for_timeout(1200)
                        surface = _resolve_form_surface(page)

                    body_text = await page.locator("body").inner_text()
                    surface_text = await surface.locator("body").inner_text() if surface != page else body_text
                    combined_text = f"{body_text}\n{surface_text}"
                    captcha_detected = await _detect_captcha(page) or (
                        surface != page and await _detect_captcha(surface)
                    )
                    login_required = bool(_AUTH_TEXT_RE.search(combined_text)) or (
                        await surface.locator("input[type='password']").count() > 0
                    )

                    filled_fields, missing_required = await _inspect_and_fill_form(
                        page=surface,
                        profile=profile,
                        cover_letter=cover_letter,
                        resume_path=resume_path,
                    )

                    await page.screenshot(path=str(screenshot_file), full_page=False)
                    final_screenshot = screenshot_url

                    if _EXPIRED_TEXT_RE.search(combined_text):
                        status = "needs_human_action"
                        error_message = "This job posting appears closed or removed on the external site."
                    elif captcha_detected:
                        status = "needs_human_action"
                        error_message = "CAPTCHA / verification check required; pre-filled form ready in browser."
                    elif login_required:
                        status = "needs_human_action"
                        error_message = "Portal requires sign-in before applying — click Open Link to apply in your browser."
                    elif not filled_fields:
                        status = "needs_human_action"
                        error_message = "No direct application form fields found here — click Open Link to apply directly."
                    elif mode == "stage_review":
                        status = "staged"
                        if missing_required:
                            error_message = f"Pre-filled {len(filled_fields)} fields; review required custom questions: {', '.join(missing_required[:4])}"
                    else:
                        if missing_required:
                            status = "needs_human_action"
                            error_message = f"Paused before submit due to unanswered required field(s): {', '.join(missing_required[:5])}"
                        else:
                            submit_btn = surface.locator(
                                "button[type='submit'], input[type='submit'], button:has-text('Submit Application'), button:has-text('Submit')"
                            ).first
                            if await submit_btn.count() == 0:
                                status = "needs_human_action"
                                error_message = "Could not locate submit button on application form."
                            else:
                                await submit_btn.click()
                                confirmed = False
                                for _ in range(7):
                                    await page.wait_for_timeout(500)
                                    cur_url = page.url
                                    cur_text = await surface.locator("body").inner_text()
                                    if _CONFIRM_TEXT_RE.search(cur_text) or _CONFIRM_URL_RE.search(cur_url):
                                        confirmed = True
                                        break
                                await page.screenshot(path=str(screenshot_file), full_page=False)
                                final_screenshot = screenshot_url
                                if confirmed:
                                    status = "applied"
                                elif await _detect_captcha(page) or (
                                    surface != page and await _detect_captcha(surface)
                                ):
                                    status = "needs_human_action"
                                    captcha_detected = True
                                    error_message = "CAPTCHA triggered on submit; finish manually in browser."
                                else:
                                    err_cnt = await surface.locator("[aria-invalid='true'], .error, .field-error, [role='alert']").count()
                                    submit_still_visible = await surface.locator(
                                        "button[type='submit'], input[type='submit'], button:has-text('Submit Application')"
                                    ).count()
                                    if err_cnt > 0 or submit_still_visible > 0:
                                        status = "needs_human_action"
                                        error_message = "Submission could not be automatically confirmed (validation or extra prompt remained); review screenshot."
                                    else:
                                        status = "applied"
                finally:
                    await browser.close()
    except Exception as exc:
        status = "failed"
        error_message = str(exc)[:400]

    done_at = utc_now_iso()
    job_app_status = status if status in ("staged", "applied", "needs_human_action", "failed") else "failed"

    with db.connect() as conn:
        conn.execute(
            """
            UPDATE applications SET
                status = ?,
                filled_fields_json = ?,
                missing_required_fields_json = ?,
                captcha_detected = ?,
                login_required = ?,
                screenshot_url = ?,
                error_message = ?,
                completed_at = ?
            WHERE id = ?
            """,
            (
                status,
                json.dumps(filled_fields),
                json.dumps(missing_required),
                1 if captcha_detected else 0,
                1 if login_required else 0,
                final_screenshot,
                error_message,
                done_at,
                attempt_id,
            ),
        )
        conn.execute(
            """
            UPDATE jobs SET
                application_status = ?,
                last_application_error = ?,
                last_screenshot_url = COALESCE(?, last_screenshot_url),
                applied_at = CASE WHEN ? = 'applied' THEN ? ELSE applied_at END
            WHERE id = ?
            """,
            (
                job_app_status,
                error_message,
                final_screenshot,
                job_app_status,
                done_at,
                job.id,
            ),
        )

    db.log_activity(
        "info" if job_app_status in ("staged", "applied") else "warning",
        "apply",
        f"{job.company} — {job.title}: {job_app_status}" + (f" ({error_message})" if error_message else ""),
        {"job_id": job.id, "attempt_id": attempt_id, "mode": mode},
    )

    return ApplicationAttempt(
        id=attempt_id,
        job_id=job.id,
        company=job.company,
        title=job.title,
        mode=mode,
        status=status,
        target_url=target_url,
        filled_fields=filled_fields,
        missing_required_fields=missing_required,
        captcha_detected=captcha_detected,
        login_required=login_required,
        screenshot_url=final_screenshot,
        cover_letter=cover_letter,
        error_message=error_message,
        created_at=now,
        completed_at=done_at,
    )
