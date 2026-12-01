from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.automation.applicator import execute_job_application
from app.db import Database
from app.engine.eligibility import evaluate_eligibility
from app.engine.matcher import score_job_against_profile
from app.engine.salary_parser import parse_salary
from app.pipeline import upsert_raw_jobs
from app.sources.google_sheet import RawIngestedJob, parse_google_sheet_url, parse_xlsx_bytes


def test_salary_parser_strict_gt_8_lpa() -> None:
    # Strictly > 8.0 LPA
    res_10 = parse_salary("CTC: 10 - 14 LPA", location="Bengaluru, India")
    assert res_10.status == "verified_gt_min"
    assert res_10.min_lpa == 10.0
    assert res_10.max_lpa == 14.0

    res_85 = parse_salary("Package: 8.5 LPA", location="Bengaluru")
    assert res_85.status == "verified_gt_min"
    assert res_85.min_lpa == 8.5

    # Exact 8.0 LPA must NOT pass strict > 8 LPA
    res_8 = parse_salary("Compensation: 8 LPA", location="Bengaluru")
    assert res_8.status == "below_or_equal_min"
    assert res_8.min_lpa == 8.0

    # Monthly stipend annualization: 75,000/month = 9.0 LPA (> 8 LPA), 50,000/month = 6.0 LPA (<= 8 LPA)
    res_mo_pass = parse_salary("Stipend ₹75,000/month", location="Bengaluru")
    assert res_mo_pass.status == "verified_gt_min"
    assert res_mo_pass.min_lpa == 9.0

    res_mo_fail = parse_salary("Salary ₹50,000 per month", location="Bengaluru")
    assert res_mo_fail.status == "below_or_equal_min"
    assert res_mo_fail.min_lpa == 6.0

    # Annual INR
    res_inr = parse_salary("Base pay ₹12,50,000 - ₹16,00,000 per annum", location="Bengaluru")
    assert res_inr.status == "verified_gt_min"
    assert res_inr.min_lpa == 12.5
    assert res_inr.max_lpa == 16.0

    # Overlapping range
    res_overlap = parse_salary("6 - 12 LPA", location="Bengaluru")
    assert res_overlap.status == "range_overlaps_min"

    # US pay transparency in India JD should remain undisclosed
    res_us_block = parse_salary(
        "The annual base salary range for this role in the US is $140,000 - $210,000.",
        location="Bengaluru, India",
    )
    assert res_us_block.status == "undisclosed"

    # Non-salary numbers ignored
    res_noise = parse_salary("Holding cost below $0.01 per deployment across 10,000+ frames in 2026.", location="Bengaluru")
    assert res_noise.status == "undisclosed"

    # Monthly FX salary ($3.5k-$5k/month -> ~$42k-$60k/yr -> ~35.5-50.7 LPA)
    res_fx_mo = parse_salary("$3.5k\u2013$5k/month", location="Worldwide")
    assert res_fx_mo.status == "verified_gt_min"
    assert res_fx_mo.min_lpa is not None and res_fx_mo.min_lpa > 30.0


def test_fresher_eligibility_catches_sheet_traps() -> None:
    # Trap 1: Sheet says "Entry level", title says "(3-5 years)"
    e1 = evaluate_eligibility(
        title="Product Solution Engineer (3-5 years)",
        description="",
        location="Bengaluru, India",
        domain="Software engineering",
        experience_label="Entry level",
    )
    assert e1.fresher_eligible is False
    assert e1.min_yoe_required == 3.0

    # Trap 2: Sheet says "Not specified", title says "SDE2 - Full Stack"
    e2 = evaluate_eligibility(
        title="SDE2 - Full Stack",
        description="",
        location="Bengaluru, India",
        domain="Software engineering",
        experience_label="Not specified",
    )
    assert e2.fresher_eligible is False

    # Trap 2b: Intermediate title marker
    e2b = evaluate_eligibility(
        title="Intermediate Software Engineer",
        description="Python and SQL",
        location="Remote",
        domain="Software engineering",
    )
    assert e2b.fresher_eligible is False

    # Trap 3: Non-engineering domain or Product Designer
    e3 = evaluate_eligibility(
        title="Compliance & Legal Intern",
        description="",
        location="Bengaluru, India",
        domain="Risk & compliance",
        experience_label="Internship",
    )
    assert e3.domain_eligible is False

    e3b = evaluate_eligibility(
        title="Product Designer",
        description="Figma design",
        location="Bengaluru",
        domain="Design",
    )
    assert e3b.domain_eligible is False

    # Trap 4: Foreign onsite or US-only remote location (including Remote - IN/MI US states)
    e4 = evaluate_eligibility(
        title="Software Engineer, New Grad",
        description="Build distributed services",
        location="San Francisco, CA, USA",
        domain="Software engineering",
        experience_label="Entry level",
    )
    assert e4.location_eligible is False

    e4b = evaluate_eligibility(
        title="Software Engineer",
        description="Python backend",
        location="Remote - IN; Remote - MI",
        domain="Software engineering",
    )
    assert e4b.location_eligible is False

    e4c = evaluate_eligibility(
        title="Software Engineer",
        description="Python backend",
        location="US - Remote",
        domain="Software engineering",
    )
    assert e4c.location_eligible is False

    # Valid fresher match even with company age phrase
    e5 = evaluate_eligibility(
        title="Software Engineer, New Grad",
        description="With over 15 years in business, we hire freshers with 0-1 years of experience in Java, Spring Boot, Python, React, and AWS.",
        location="Bengaluru, India",
        domain="Software engineering",
        experience_label="Entry level",
    )
    assert e5.fresher_eligible is True
    assert e5.location_eligible is True
    assert e5.domain_eligible is True


def test_google_sheet_url_and_xlsx_parsing() -> None:
    sid, gid = parse_google_sheet_url(
        "https://docs.google.com/spreadsheets/d/182mCYN2zibLJToZ3fDRYc-Ki0dFesZ0jD0EBHlsFzpk/htmlview#gid=0"
    )
    assert sid == "182mCYN2zibLJToZ3fDRYc-Ki0dFesZ0jD0EBHlsFzpk"
    assert gid == "0"

    # Build a minimal valid XLSX with hyperlink + Excel serial date 46347 (2026-11-21)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "xl/sharedStrings.xml",
            """<?xml version="1.0" encoding="UTF-8"?>
            <sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
              <si><t>Bengaluru jobs</t></si>
              <si><t>Company</t></si>
              <si><t>Role</t></si>
              <si><t>Domain</t></si>
              <si><t>Experience</t></si>
              <si><t>Apply</t></si>
              <si><t>Added</t></si>
              <si><t>Stripe</t></si>
              <si><t>Software Engineer, New Grad</t></si>
              <si><t>Software engineering</t></si>
              <si><t>Entry level</t></si>
              <si><t>Apply →</t></si>
            </sst>""",
        )
        z.writestr(
            "xl/worksheets/_rels/sheet1.xml.rels",
            """<?xml version="1.0" encoding="UTF-8"?>
            <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
              <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="https://irisjobs.live/job/stripe-new-grad"/>
            </Relationships>""",
        )
        z.writestr(
            "xl/worksheets/sheet1.xml",
            """<?xml version="1.0" encoding="UTF-8"?>
            <worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
                       xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
              <sheetData>
                <row r="1"><c r="A1" t="s"><v>0</v></c></row>
                <row r="2">
                  <c r="A2" t="s"><v>1</v></c><c r="B2" t="s"><v>2</v></c>
                  <c r="C2" t="s"><v>3</v></c><c r="D2" t="s"><v>4</v></c>
                  <c r="E2" t="s"><v>5</v></c><c r="F2" t="s"><v>6</v></c>
                </row>
                <row r="3">
                  <c r="A3" t="s"><v>7</v></c><c r="B3" t="s"><v>8</v></c>
                  <c r="C3" t="s"><v>9</v></c><c r="D3" t="s"><v>10</v></c>
                  <c r="E3" t="s"><v>11</v></c><c r="F3"><v>46347</v></c>
                </row>
              </sheetData>
              <hyperlinks>
                <hyperlink ref="E3" r:id="rId1"/>
              </hyperlinks>
            </worksheet>""",
        )
    jobs, meta = parse_xlsx_bytes(buf.getvalue(), "https://example.com")
    assert len(jobs) == 1
    assert jobs[0].company == "Stripe"
    assert jobs[0].title == "Software Engineer, New Grad"
    assert jobs[0].apply_url == "https://irisjobs.live/job/stripe-new-grad"
    assert jobs[0].posted_at == "2026-11-21"
    assert "Bengaluru" in meta["default_location"]


def test_real_downloaded_sheet_if_present() -> None:
    p = Path("/tmp/sheet_check.xlsx")
    if not p.exists():
        pytest.skip("Optional downloaded sheet not present in /tmp")
    jobs, _ = parse_xlsx_bytes(p.read_bytes(), "https://docs.google.com/spreadsheets/d/test")
    assert len(jobs) > 3000
    assert any(j.company == "Stripe" and "New Grad" in j.title and "irisjobs.live" in j.apply_url for j in jobs)


def test_matcher_scores_shriya_profile_accurately(tmp_path: Path) -> None:
    db = Database(db_path=tmp_path / "test.db")
    profile = db.get_profile()
    high = score_job_against_profile(
        profile=profile,
        title="Software Engineer - Backend & AI (New Grad)",
        description="Hiring freshers skilled in Java, Spring Boot, Python, React, SQL, AWS, Docker, RAG, LangChain.",
        domain="Software engineering",
        location_eligible=True,
        fresher_eligible=True,
        domain_eligible=True,
        has_direct_ats=True,
        is_new_incoming=True,
    )
    assert high.score >= 80
    assert "Java" in high.matched_skills
    assert "Spring Boot" in high.matched_skills
    assert "AWS" in high.matched_skills


def test_api_ingest_filter_and_policy_re_eval(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import app.main as main_mod

    test_db = Database(db_path=tmp_path / "api_test.db")
    monkeypatch.setattr(main_mod, "db", test_db)
    monkeypatch.setattr(main_mod.scheduler, "db", test_db)

    with TestClient(main_mod.app) as client:
        r_health = client.get("/api/health")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"

        # Ingest 1 qualifying incoming job (>8 LPA fresher), 1 low-CTC job (6 LPA), 1 senior job (18 LPA)
        r1 = client.post(
            "/api/jobs/ingest",
            json={
                "company": "Acme AI Bengaluru",
                "title": "Software Engineer - 1 (Java & AI)",
                "location": "Bengaluru, India",
                "salary_text": "12 - 15 LPA",
                "description": "Fresher / 0-1 years experience in Java, Spring Boot, Python, LLM, RAG, AWS.",
                "apply_url": "https://example.com/apply/acme-1",
            },
        )
        assert r1.status_code == 200
        assert len(r1.json()["qualified_new_ids"]) == 1

        r2 = client.post(
            "/api/jobs/ingest",
            json={
                "company": "LowPay Co",
                "title": "Junior Software Engineer",
                "location": "Bengaluru, India",
                "salary_text": "6 LPA",
                "description": "Python, SQL, React",
                "apply_url": "https://example.com/apply/lowpay",
            },
        )
        assert r2.status_code == 200
        assert len(r2.json()["qualified_new_ids"]) == 0

        r3 = client.post(
            "/api/jobs/ingest",
            json={
                "company": "SeniorCorp",
                "title": "Senior Backend Engineer",
                "location": "Bengaluru, India",
                "salary_text": "28 LPA",
                "description": "5+ years experience in Java",
                "apply_url": "https://example.com/apply/senior",
            },
        )
        assert r3.status_code == 200
        assert len(r3.json()["qualified_new_ids"]) == 0

        q_list = client.get("/api/jobs?tab=qualified").json()
        assert q_list["total"] == 1
        assert q_list["items"][0]["company"] == "Acme AI Bengaluru"
        assert q_list["items"][0]["discovery_status"] == "new_incoming"

        r_root = client.get("/")
        assert r_root.status_code == 200
        assert "JobPulse" in r_root.text


@pytest.mark.asyncio
async def test_playwright_applicator_stage_submit_and_captcha_safety(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.automation.applicator as app_mod

    monkeypatch.setattr(app_mod, "SCREENSHOTS_DIR", tmp_path / "screenshots")
    (tmp_path / "screenshots").mkdir()
    site_dir = tmp_path / "site"
    site_dir.mkdir()

    (site_dir / "ats.html").write_text(
        """<!doctype html>
        <html><body>
          <h1>Apply for Software Engineer New Grad</h1>
          <form action="submitted.html" method="get">
            <label for="fname">First Name</label>
            <input id="fname" name="first_name" required>
            <label for="lname">Last Name</label>
            <input id="lname" name="last_name" required>
            <label for="email">Email</label>
            <input id="email" type="email" name="email" required>
            <label for="phone">Phone</label>
            <input id="phone" name="phone" required>
            <label for="linkedin">LinkedIn</label>
            <input id="linkedin" name="linkedin">
            <label for="yoe">Years of Experience</label>
            <input id="yoe" name="yoe" required>
            <label for="resume">Resume</label>
            <input id="resume" type="file" name="resume">
            <label for="cover">Cover Letter</label>
            <textarea id="cover" name="cover_letter"></textarea>
            <button type="submit">Submit Application</button>
          </form>
        </body></html>""",
        encoding="utf-8",
    )
    (site_dir / "submitted.html").write_text(
        "<!doctype html><html><body><h1>Thank you for applying! Your application has been received.</h1></body></html>",
        encoding="utf-8",
    )
    (site_dir / "captcha.html").write_text(
        """<!doctype html>
        <html><body>
          <h1>Apply</h1>
          <form>
            <input name="email" required>
            <div class="g-recaptcha" data-sitekey="fake-test-key"></div>
            <button type="submit">Submit</button>
          </form>
        </body></html>""",
        encoding="utf-8",
    )

    db = Database(db_path=tmp_path / "pw.db")
    _, _, q_ids = upsert_raw_jobs(
        db,
        [
            RawIngestedJob(
                company="TestATS",
                title="Software Engineer New Grad",
                domain="Software engineering",
                location="Bengaluru, India",
                experience_label="Entry level",
                salary_text="12 LPA",
                description="Java, Spring Boot, Python, React, AWS",
                apply_url=(site_dir / "ats.html").as_uri(),
            ),
            RawIngestedJob(
                company="CaptchaATS",
                title="Software Engineer New Grad",
                domain="Software engineering",
                location="Bengaluru, India",
                experience_label="Entry level",
                salary_text="12 LPA",
                description="Java, Python, AWS",
                apply_url=(site_dir / "captcha.html").as_uri(),
            ),
        ],
        source_id=None,
        source_name="LocalTest",
        source_type="greenhouse",
        force_new_incoming=True,
    )
    assert len(q_ids) == 2

    job_ok = db.get_job(q_ids[0])
    job_cap = db.get_job(q_ids[1])
    assert job_ok is not None and job_cap is not None

    staged = await execute_job_application(db, job_ok, mode="stage_review")
    assert staged.status == "staged", f"error={staged.error_message}"
    assert staged.filled_fields["email"] == "shriya.mohanty082004@gmail.com"
    assert staged.filled_fields["first_name"] == "Shriya"
    assert staged.filled_fields["experience_years"] == "0"
    assert "resume_pdf" in staged.filled_fields
    assert staged.screenshot_url is not None

    submitted = await execute_job_application(db, job_ok, mode="live_submit")
    assert submitted.status == "applied", f"error={submitted.error_message}"

    blocked = await execute_job_application(db, job_cap, mode="live_submit")
    assert blocked.status == "needs_human_action", f"error={blocked.error_message}"
    assert blocked.captcha_detected is True


def test_indian_portal_parsers_and_filter_integration(tmp_path: Path) -> None:
    from app.sources.ats_connectors import (
        parse_instahyre_payload,
        parse_internshala_html,
        parse_jobfound_payload,
        parse_unstop_payload,
    )

    jf_jobs, jf_more = parse_jobfound_payload(
        {
            "hasMore": True,
            "jobs": [
                {
                    "$id": "jf1",
                    "title": "Full-Stack Engineer",
                    "companyName": "SafeAI Global",
                    "salary": "36-45 LPA",
                    "experience": "0",
                    "domain": "Engineering and Development",
                    "location": "Bengaluru",
                    "country": "India",
                    "jobType": "Full-time",
                    "skills": "Python, TypeScript, React, SQL, AWS",
                    "description": "Build AI and web systems.",
                    "applyUrl": "https://jobs.ashbyhq.com/safeai/123",
                    "postedAt": "2026-12-01T06:00:00Z",
                }
            ],
        }
    )
    assert jf_more is True
    assert len(jf_jobs) == 1
    assert jf_jobs[0].salary_text == "36-45 LPA"

    ih_jobs = parse_instahyre_payload(
        {
            "objects": [
                {
                    "id": 455619,
                    "title": "Python AI Engineer",
                    "candidate_title": "Python AI Engineer",
                    "locations": "Bangalore",
                    "keywords": ["Python", "LLM", "FastAPI", "RAG"],
                    "public_url": "https://www.instahyre.com/job-455619-python-ai/",
                    "sourced_apply_url": "https://boards.greenhouse.io/nitor/jobs/455619",
                    "employer": {"company_name": "Nitor Infotech", "instahyre_note_short": "AI solutions."},
                }
            ]
        }
    )
    assert len(ih_jobs) == 1
    assert ih_jobs[0].apply_url == "https://boards.greenhouse.io/nitor/jobs/455619"

    un_jobs = parse_unstop_payload(
        {
            "data": {
                "data": [
                    {
                        "id": 991,
                        "title": "Software Developer",
                        "public_url": "jobs/software-developer-mojingo-991",
                        "organisation": {"name": "Mojingo Private Limited"},
                        "jobDetail": {
                            "min_salary": 1200000,
                            "max_salary": 1500000,
                            "pay_in": "annually",
                            "locations": ["Bengaluru"],
                            "timing": "full_time",
                            "not_disclosed": False,
                        },
                        "filters": [{"name": "Fresher"}],
                        "required_skills": [{"skill_name": "Java"}, {"skill_name": "Spring Boot"}],
                        "details": "<p>Fresher backend developer using Java, Spring Boot, React, SQL, AWS.</p>",
                    },
                    {
                        "id": 992,
                        "title": "Junior Software Developer",
                        "public_url": "jobs/lowpay-992",
                        "organisation": {"name": "Mellow Vault"},
                        "jobDetail": {
                            "min_salary": 400000,
                            "max_salary": 400000,
                            "pay_in": "annually",
                            "locations": ["Bengaluru"],
                            "timing": "full_time",
                            "not_disclosed": False,
                        },
                        "filters": [{"name": "Fresher"}],
                        "details": "<p>Java Spring Boot fresher.</p>",
                    },
                ]
            }
        }
    )
    assert len(un_jobs) == 2

    is_html = """
    <div class="individual_internship" internshipid="333">
      <a class="job-title-href" href="/job/detail/sde-fresher-123">Software Developer</a>
      <p class="company-name">AlphaTech</p>
      <div class="locations"><a>Bengaluru</a></div>
      <div><i class="ic-16-money"></i><span class="desktop">₹ 9,00,000 - 12,00,000 /year</span><span class="mobile">9-12 LPA</span></div>
      <div><i class="ic-16-briefcase"></i><span>No experience required</span></div>
      <div class="job_skill">Python</div><div class="job_skill">React</div><div class="job_skill">AWS</div><div class="job_skill">Java</div>
    </div>
    """
    is_jobs = parse_internshala_html(is_html)
    assert len(is_jobs) == 1
    assert is_jobs[0].salary_text == "₹ 9,00,000 - 12,00,000 /year"

    db = Database(db_path=tmp_path / "portals.db")
    _, _, q_jf = upsert_raw_jobs(db, jf_jobs, None, "Jobfound India", "jobfound")
    _, _, q_un = upsert_raw_jobs(db, un_jobs, None, "Unstop", "unstop")
    _, _, q_is = upsert_raw_jobs(db, is_jobs, None, "Internshala", "internshala")
    _, _, _ = upsert_raw_jobs(db, ih_jobs, None, "Instahyre", "instahyre")

    assert len(q_jf) == 1
    assert len(q_un) == 1  # Mojingo 12-15 LPA qualifies; Mellow 4 LPA is filtered out
    assert len(q_is) == 1
    assert db.get_job(q_jf[0]).direct_ats_provider == "ashby"  # type: ignore[union-attr]


def test_instant_webhook_arrival_parses_email_and_raw_alerts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    import app.main as main_mod

    test_db = Database(db_path=tmp_path / "webhook_test.db")
    monkeypatch.setattr(main_mod, "db", test_db)
    monkeypatch.setattr(main_mod.scheduler, "db", test_db)

    with TestClient(main_mod.app) as client:
        # 1. Raw forwarded email / alert text with URL + package + fresher role
        resp = client.post(
            "/api/webhooks/incoming",
            json={
                "subject": "New Job Alert: Software Engineer at Freshworks",
                "body": "Freshworks is hiring Entry level Software Engineer (0 years) in Bengaluru. Compensation: 14 LPA. Skills: Java, Spring Boot, Python, React, AWS, SQL. Apply now: https://boards.greenhouse.io/freshworks/jobs/777",
                "source_name": "Gmail Job Alert",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["processed"] == 1
        assert data["new"] == 1
        assert len(data["qualified_new_ids"]) == 1
        arrival = data["arrivals"][0]
        assert arrival["company"] == "Freshworks"
        assert arrival["qualified_strict"] is True

        # 2. Policy change to fast 30s live watch succeeds
        pol = client.get("/api/policy").json()
        pol["poll_interval_seconds"] = 30
        pol_res = client.put("/api/policy", json=pol)
        assert pol_res.status_code == 200
        assert pol_res.json()["poll_interval_seconds"] == 30


@pytest.mark.asyncio
async def test_live_auto_apply_ashby_checkbox_and_radio_submission(tmp_path: Path) -> None:
    from app.automation.applicator import execute_job_application

    site_dir = tmp_path / "ashby_site"
    site_dir.mkdir()
    thank_you = site_dir / "thank-you.html"
    thank_you.write_text("<html><body><h1>Thank you for applying! Confirmation email sent.</h1></body></html>", encoding="utf-8")

    app_page = site_dir / "application.html"
    app_page.write_text(
        f"""<!doctype html>
        <html><body>
          <div class="ashby-application-form-container">
            <label for="_systemfield_name">Name</label>
            <input id="_systemfield_name" name="_systemfield_name" type="text" required>
            <label for="_systemfield_email">Email</label>
            <input id="_systemfield_email" name="_systemfield_email" type="email" required>
            <label for="_systemfield_resume">Resume</label>
            <input id="_systemfield_resume" type="file">
            <fieldset>
              <legend>Authorized to work in India?</legend>
              <input type="radio" id="r_yes" name="work_auth" value="yes"><label for="r_yes">Yes</label>
              <input type="radio" id="r_no" name="work_auth" value="no"><label for="r_no">No</label>
            </fieldset>
            <input type="checkbox" id="consent"><label for="consent">I agree to privacy policy</label>
            <button type="submit" onclick="window.location.href='{thank_you.as_uri()}'">Submit Application</button>
          </div>
        </body></html>""",
        encoding="utf-8",
    )

    db = Database(db_path=tmp_path / "autopilot.db")
    assert db.get_policy().auto_apply_enabled is True
    assert db.get_policy().auto_apply_mode == "live_submit"

    _, _, q_ids = upsert_raw_jobs(
        db,
        [
            RawIngestedJob(
                company="AshbyOpenCo",
                title="Software Engineer New Grad",
                domain="Software engineering",
                location="Bengaluru, India",
                experience_label="Entry level",
                salary_text="15 LPA",
                description="Java, Spring Boot, Python, React, AWS",
                apply_url=app_page.as_uri(),
            )
        ],
        None,
        "Webhook",
        "webhook",
        force_new_incoming=True,
    )
    job = db.get_job(q_ids[0])
    assert job is not None
    res = await execute_job_application(db, job, mode="live_submit")
    assert res.status == "applied", f"error={res.error_message}"
    assert res.filled_fields.get("privacy_consent") == "Accepted"
    assert res.filled_fields.get("work_authorization") == "Yes"
    assert "resume_pdf" in res.filled_fields
