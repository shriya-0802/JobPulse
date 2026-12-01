from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from reportlab.lib.pagesizes import LETTER
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas

from app.config import DB_PATH, DEFAULT_GOOGLE_SHEET_URL, DEFAULT_RESUME_PDF_PATH
from app.models import (
    ApplicationAttempt,
    CandidateProfile,
    FilterPolicy,
    InternshipItem,
    JobRecord,
    JobSource,
    ProjectItem,
)

_DB_LOCK = threading.RLock()


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def default_profile() -> CandidateProfile:
    return CandidateProfile(
        full_name="Shriya Mohanty",
        headline="Software Engineer — Java Spring Boot — Python — JavaScript — AI/LLM Integration — AWS",
        email="shriya.mohanty082004@gmail.com",
        phone="+91-6377575469",
        location="Bengaluru, Karnataka, India",
        preferred_locations=["Bengaluru", "Bangalore", "Karnataka", "India", "Remote", "Hybrid"],
        degree="Bachelor of Technology, Computer Science and Engineering",
        college="Vellore Institute of Technology, Chennai",
        graduation_year=2026,
        cgpa="8.23/10",
        full_time_yoe=0.0,
        internship_count=2,
        internships=[
            InternshipItem(
                role="Data Analyst Intern",
                company="Bourntec Solutions Inc.",
                location="Bhubaneswar, India",
                duration="May 2025 - Jun 2025",
                highlights=[
                    "Developed real-time aviation analytics dashboards in Power BI integrating REST API, Excel, and GIS data across 10+ routes.",
                    "Automated manual dashboard refresh and reporting workflows, shortening report generation time by 40%.",
                    "Optimized Import and DirectQuery data models, improving dashboard load performance by 30%.",
                ],
            ),
            InternshipItem(
                role="Data and AI Intern",
                company="CSM Tech",
                location="India",
                duration="Jun 2024 - Jul 2024",
                highlights=[
                    "Developed LangChain-based Retrieval-Augmented Generation (RAG) pipelines, lowering LLM response latency by 25%.",
                    "Automated manual Python-based data processing workflows, saving 15+ hours of analyst effort weekly.",
                    "Built enterprise Power BI dashboards, compressing reporting turnaround time by 50%.",
                ],
            ),
            InternshipItem(
                role="Research Intern",
                company="Indian Institute of Technology Bhubaneswar",
                location="India",
                duration="May 2024 - Jul 2024",
                highlights=[
                    "Developed deep learning license plate recognition models achieving 92% recognition accuracy.",
                    "Evaluated model outputs and curbed false positive detections by 30% across 10,000+ video frames.",
                ],
            ),
        ],
        skills=[
            "Java",
            "Spring Boot",
            "Python",
            "JavaScript",
            "TypeScript",
            "SQL",
            "C++",
            "React.js",
            "Next.js",
            "React Native",
            "Node.js",
            "Express.js",
            "FastAPI",
            "REST APIs",
            "Microservices",
            "LLM / GenAI",
            "Prompt Design",
            "RAG",
            "LangChain",
            "NLP",
            "TensorFlow",
            "Keras",
            "MySQL",
            "MongoDB",
            "Redis",
            "Power BI",
            "AWS",
            "Docker",
            "CI/CD",
            "Git",
            "DSA",
            "System Design",
        ],
        projects=[
            ProjectItem(
                name="Email Writer Assistant",
                stack=["Java 17", "Spring Boot 3.3.5", "REST API", "React 18.3", "Chrome Extension (MV3)", "Gemini AI"],
                highlights=["Engineered full-stack end-to-end email automation with 5 tone styles and Manifest V3 Chrome Extension."],
            ),
            ProjectItem(
                name="Vercel-like Deployment Platform",
                stack=["Java", "Docker", "Amazon ECS", "AWS Fargate", "Amazon ECR", "AWS S3", "Redis", "CI/CD"],
                highlights=["Automated frontend build and release pipelines from 50+ GitHub repositories, cutting deploy time by 40%."],
            ),
            ProjectItem(
                name="Cursor IDE AI Frontend Project Generator",
                stack=["Node.js", "React", "Next.js", "LLM APIs", "Groq"],
                highlights=["AI-powered CLI generating React/Next.js/Vite scaffolds from natural language prompts, cutting boilerplate by ~70%."],
            ),
        ],
        certifications=[
            "Introduction to Generative AI - Google (2024)",
            "Introduction to Large Language Models - Google (2024)",
            "Vector Search and Embeddings - Google (2024)",
        ],
        linkedin_url="https://www.linkedin.com/in/shriya-mohanty-513502278",
        resume_path=str(DEFAULT_RESUME_PDF_PATH),
    )


def ensure_default_resume_pdf(profile: CandidateProfile, out_path: Path = DEFAULT_RESUME_PDF_PATH) -> Path:
    if out_path.exists() and out_path.stat().st_size > 1000:
        return out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(out_path), pagesize=LETTER)
    _width, height = LETTER
    y = height - 0.65 * inch

    def write_line(text: str, font: str = "Helvetica", size: int = 9.5, step: float = 13.0) -> None:
        nonlocal y
        if y < 0.65 * inch:
            c.showPage()
            y = height - 0.65 * inch
        c.setFont(font, size)
        c.drawString(0.65 * inch, y, text[:110])
        y -= step

    write_line(profile.full_name.upper(), "Helvetica-Bold", 15, 18)
    write_line(profile.headline, "Helvetica", 9.5, 14)
    write_line(f"{profile.location} | {profile.phone} | {profile.email} | {profile.linkedin_url}", "Helvetica", 8.5, 16)

    write_line("SUMMARY", "Helvetica-Bold", 11, 14)
    write_line(f"{profile.degree}, {profile.college} ({profile.graduation_year}, CGPA: {profile.cgpa}).", "Helvetica", 9.2, 13)
    write_line("Fresher (0 full-time YOE) with hands-on internship & project experience in Java Spring Boot, Python, React, AWS, and LLM/RAG.", "Helvetica", 9.2, 16)

    write_line("TECHNICAL SKILLS", "Helvetica-Bold", 11, 14)
    skill_line = ", ".join(profile.skills)
    while skill_line:
        write_line(skill_line[:95], "Helvetica", 9.0, 12)
        skill_line = skill_line[95:].lstrip(", ")
    y -= 4

    write_line("INTERNSHIPS", "Helvetica-Bold", 11, 14)
    for item in profile.internships:
        write_line(f"{item.role} | {item.company} ({item.duration})", "Helvetica-Bold", 9.5, 13)
        for h in item.highlights[:2]:
            write_line(f"- {h}", "Helvetica", 8.8, 12)
    y -= 4

    write_line("PROJECTS", "Helvetica-Bold", 11, 14)
    for proj in profile.projects:
        write_line(f"{proj.name} | {', '.join(proj.stack)}", "Helvetica-Bold", 9.5, 13)
        for h in proj.highlights[:1]:
            write_line(f"- {h}", "Helvetica", 8.8, 12)

    c.save()
    return out_path


DEFAULT_SEED_SOURCES = [
    ("Bengaluru Curated Jobs Sheet (Iris)", "google_sheet", DEFAULT_GOOGLE_SHEET_URL, True, "User-provided Bengaluru sheet with 3,300+ roles across 395 companies"),
    ("Stripe Careers (Greenhouse)", "greenhouse", "stripe", True, "Official Greenhouse board — cross-enriches Stripe New Grad & Intern roles"),
    ("Rubrik Careers (Greenhouse)", "greenhouse", "rubrik", True, "Official Greenhouse board — cross-enriches Rubrik Bengaluru SWE & Intern roles"),
    ("Sarvam AI Careers (Ashby)", "ashby", "sarvam", True, "Official Ashby board — India AI/LLM roles in Bengaluru"),
    ("Fivetran Careers (Greenhouse)", "greenhouse", "fivetran", True, "Official Greenhouse board — Bengaluru SWE & Data roles"),
    ("Samsara Careers (Greenhouse)", "greenhouse", "samsara", True, "Official Greenhouse board"),
    ("Zscaler Careers (Greenhouse)", "greenhouse", "zscaler", True, "Official Greenhouse board — Bengaluru engineering"),
    ("Groww Careers (Greenhouse)", "greenhouse", "groww", True, "Official Greenhouse board — Bengaluru fintech"),
    ("Meesho Careers (Lever)", "lever", "meesho", True, "Official Lever board — Bengaluru e-commerce engineering"),
    ("CRED Careers (Lever)", "lever", "cred", True, "Official Lever board — Bengaluru fintech engineering"),
    ("Databricks Careers (Greenhouse)", "greenhouse", "databricks", True, "Official Greenhouse board — Bengaluru Data & AI"),
    ("Remotive Software Dev (Remote)", "remotive", "https://remotive.com/api/remote-jobs?category=software-development&limit=50", True, "Global remote software engineering feed with frequent salary disclosure"),
    ("Himalayas Remote & India Tech", "himalayas", "https://himalayas.app/jobs/api?limit=50", True, "Live remote/India feed with structured salary & seniority metadata"),
    ("Arbeitnow Remote & Tech Feed", "arbeitnow", "https://www.arbeitnow.com/api/job-board-api", True, "Public live tech job board feed"),
    ("Jobfound India", "jobfound", "https://jobfound.org/api/jobs?location=India&limit=50", True, "India & remote software feed with explicit packages and direct career links"),
    ("Instahyre India", "instahyre", "https://www.instahyre.com/api/v1/job_search?years=0&limit=30", True, "Entry-level India tech roles across startups & MNCs matched to Python, Java, React, AI skills"),
    ("Unstop Fresher Tech Jobs", "unstop", "https://unstop.com/api/public/opportunity/search-result?opportunity=jobs&per_page=30&usertype=fresher", True, "Indian campus & fresher software engineering board with verified INR compensation ranges"),
    ("Internshala Fresher Software Jobs", "internshala", "https://internshala.com/fresher-jobs/software-development-jobs/", True, "Fresher software jobs board with annual INR pay & no-experience filter"),
]


class Database:
    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self._seed_defaults()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        with _DB_LOCK:
            conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS kv_config (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sources (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    url_or_slug TEXT NOT NULL UNIQUE,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    notes TEXT NOT NULL DEFAULT '',
                    last_synced_at TEXT,
                    last_status TEXT NOT NULL DEFAULT 'never',
                    last_error TEXT,
                    last_total_count INTEGER NOT NULL DEFAULT 0,
                    last_new_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS jobs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fingerprint TEXT NOT NULL UNIQUE,
                    source_id INTEGER REFERENCES sources(id) ON DELETE SET NULL,
                    source_name TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    company TEXT NOT NULL,
                    title TEXT NOT NULL,
                    domain TEXT NOT NULL DEFAULT '',
                    location TEXT NOT NULL DEFAULT '',
                    experience_label TEXT NOT NULL DEFAULT '',
                    job_type TEXT NOT NULL DEFAULT 'full_time',
                    discovery_status TEXT NOT NULL DEFAULT 'present',
                    posted_at TEXT,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    apply_url TEXT NOT NULL,
                    direct_ats_url TEXT,
                    direct_ats_provider TEXT,
                    description TEXT NOT NULL DEFAULT '',
                    skills_extracted_json TEXT NOT NULL DEFAULT '[]',
                    salary_raw TEXT NOT NULL DEFAULT '',
                    salary_currency TEXT NOT NULL DEFAULT '',
                    salary_min_lpa REAL,
                    salary_max_lpa REAL,
                    salary_manual_override INTEGER NOT NULL DEFAULT 0,
                    package_status TEXT NOT NULL DEFAULT 'undisclosed',
                    package_note TEXT NOT NULL DEFAULT '',
                    min_yoe_required REAL,
                    max_yoe_required REAL,
                    fresher_eligible INTEGER NOT NULL DEFAULT 0,
                    fresher_reason TEXT NOT NULL DEFAULT '',
                    location_eligible INTEGER NOT NULL DEFAULT 0,
                    location_reason TEXT NOT NULL DEFAULT '',
                    domain_eligible INTEGER NOT NULL DEFAULT 0,
                    domain_reason TEXT NOT NULL DEFAULT '',
                    match_score INTEGER NOT NULL DEFAULT 0,
                    matched_skills_json TEXT NOT NULL DEFAULT '[]',
                    missing_skills_json TEXT NOT NULL DEFAULT '[]',
                    rejection_reasons_json TEXT NOT NULL DEFAULT '[]',
                    qualified_strict INTEGER NOT NULL DEFAULT 0,
                    qualified_undisclosed_review INTEGER NOT NULL DEFAULT 0,
                    application_status TEXT NOT NULL DEFAULT 'not_applied',
                    last_application_error TEXT,
                    last_screenshot_url TEXT,
                    applied_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_jobs_qualified ON jobs(qualified_strict, fresher_eligible, match_score DESC);
                CREATE INDEX IF NOT EXISTS idx_jobs_discovery ON jobs(discovery_status, last_seen_at DESC);
                CREATE INDEX IF NOT EXISTS idx_jobs_app_status ON jobs(application_status);

                CREATE TABLE IF NOT EXISTS applications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                    company TEXT NOT NULL,
                    title TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    status TEXT NOT NULL,
                    target_url TEXT NOT NULL,
                    filled_fields_json TEXT NOT NULL DEFAULT '{}',
                    missing_required_fields_json TEXT NOT NULL DEFAULT '[]',
                    captcha_detected INTEGER NOT NULL DEFAULT 0,
                    login_required INTEGER NOT NULL DEFAULT 0,
                    screenshot_url TEXT,
                    cover_letter TEXT NOT NULL DEFAULT '',
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    completed_at TEXT
                );

                CREATE TABLE IF NOT EXISTS activity_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    level TEXT NOT NULL,
                    category TEXT NOT NULL,
                    message TEXT NOT NULL,
                    meta_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                """
            )

    def _seed_defaults(self) -> None:
        now = utc_now_iso()
        prof = default_profile()
        ensure_default_resume_pdf(prof)
        with self.connect() as conn:
            row = conn.execute("SELECT key FROM kv_config WHERE key='profile'").fetchone()
            if not row:
                conn.execute(
                    "INSERT INTO kv_config (key, value_json, updated_at) VALUES (?, ?, ?)",
                    ("profile", prof.model_dump_json(), now),
                )
            row_pol = conn.execute("SELECT key FROM kv_config WHERE key='policy'").fetchone()
            if not row_pol:
                pol = FilterPolicy()
                conn.execute(
                    "INSERT INTO kv_config (key, value_json, updated_at) VALUES (?, ?, ?)",
                    ("policy", pol.model_dump_json(), now),
                )

            existing_sources = conn.execute("SELECT COUNT(*) AS c FROM sources").fetchone()["c"]
            if existing_sources == 0:
                for name, stype, url, enabled, notes in DEFAULT_SEED_SOURCES:
                    conn.execute(
                        """
                        INSERT INTO sources (name, source_type, url_or_slug, enabled, notes, created_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (name, stype, url, 1 if enabled else 0, notes, now),
                    )
            portal_flag = conn.execute("SELECT key FROM kv_config WHERE key='seed_v2_portals_added'").fetchone()
            if not portal_flag:
                for name, stype, url, enabled, notes in DEFAULT_SEED_SOURCES:
                    if stype in ("jobfound", "instahyre", "unstop", "internshala"):
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO sources (name, source_type, url_or_slug, enabled, notes, created_at)
                            VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (name, stype, url, 1 if enabled else 0, notes, now),
                        )
                conn.execute(
                    "INSERT INTO kv_config (key, value_json, updated_at) VALUES ('seed_v2_portals_added', 'true', ?)",
                    (now,),
                )
            autopilot_flag = conn.execute("SELECT key FROM kv_config WHERE key='seed_v3_autopilot_live_v1'").fetchone()
            if not autopilot_flag:
                cur_pol_row = conn.execute("SELECT value_json FROM kv_config WHERE key='policy'").fetchone()
                pol_obj = FilterPolicy.model_validate_json(cur_pol_row["value_json"]) if cur_pol_row else FilterPolicy()
                pol_obj.auto_apply_enabled = True
                pol_obj.auto_apply_mode = "live_submit"
                if pol_obj.poll_interval_seconds >= 900:
                    pol_obj.poll_interval_seconds = 120
                conn.execute(
                    """
                    INSERT INTO kv_config (key, value_json, updated_at)
                    VALUES ('policy', ?, ?)
                    ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at
                    """,
                    (pol_obj.model_dump_json(), now),
                )
                conn.execute(
                    "INSERT INTO kv_config (key, value_json, updated_at) VALUES ('seed_v3_autopilot_live_v1', 'true', ?)",
                    (now,),
                )
            clean_flag = conn.execute("SELECT key FROM kv_config WHERE key='seed_v4_clean_labels_v1'").fetchone()
            if not clean_flag:
                conn.execute("UPDATE sources SET name='Jobfound India' WHERE source_type='jobfound'")
                conn.execute("UPDATE sources SET name='Instahyre India' WHERE source_type='instahyre'")
                conn.execute("UPDATE jobs SET source_name='Jobfound India' WHERE source_type='jobfound'")
                conn.execute("UPDATE jobs SET source_name='Instahyre India' WHERE source_type='instahyre'")
                # Reset any misleading empty 'staged' runs where 0 fields were filled
                conn.execute(
                    """
                    UPDATE jobs SET application_status = 'needs_human_action',
                                    last_application_error = 'Open the job link to apply directly on the portal.'
                    WHERE id IN (
                        SELECT job_id FROM applications WHERE status = 'staged' AND filled_fields_json = '{}'
                    )
                    """
                )
                conn.execute(
                    "UPDATE applications SET status = 'needs_human_action', error_message = 'Open the job link to apply directly on the portal.' WHERE status = 'staged' AND filled_fields_json = '{}'"
                )
                conn.execute(
                    "INSERT INTO kv_config (key, value_json, updated_at) VALUES ('seed_v4_clean_labels_v1', 'true', ?)",
                    (now,),
                )

    def get_profile(self) -> CandidateProfile:
        with self.connect() as conn:
            row = conn.execute("SELECT value_json FROM kv_config WHERE key='profile'").fetchone()
            if not row:
                return default_profile()
            return CandidateProfile.model_validate_json(row["value_json"])

    def save_profile(self, profile: CandidateProfile) -> CandidateProfile:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO kv_config (key, value_json, updated_at)
                VALUES ('profile', ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at
                """,
                (profile.model_dump_json(), utc_now_iso()),
            )
        return profile

    def get_policy(self) -> FilterPolicy:
        with self.connect() as conn:
            row = conn.execute("SELECT value_json FROM kv_config WHERE key='policy'").fetchone()
            if not row:
                return FilterPolicy()
            return FilterPolicy.model_validate_json(row["value_json"])

    def save_policy(self, policy: FilterPolicy) -> FilterPolicy:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO kv_config (key, value_json, updated_at)
                VALUES ('policy', ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at
                """,
                (policy.model_dump_json(), utc_now_iso()),
            )
        return policy

    def list_sources(self) -> list[JobSource]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM sources ORDER BY id ASC").fetchall()
            return [
                JobSource(
                    id=r["id"],
                    name=r["name"],
                    source_type=r["source_type"],
                    url_or_slug=r["url_or_slug"],
                    enabled=bool(r["enabled"]),
                    notes=r["notes"],
                    last_synced_at=r["last_synced_at"],
                    last_status=r["last_status"],
                    last_error=r["last_error"],
                    last_total_count=r["last_total_count"],
                    last_new_count=r["last_new_count"],
                    created_at=r["created_at"],
                )
                for r in rows
            ]

    def get_source(self, source_id: int) -> JobSource | None:
        with self.connect() as conn:
            r = conn.execute("SELECT * FROM sources WHERE id=?", (source_id,)).fetchone()
            if not r:
                return None
            return JobSource(
                id=r["id"],
                name=r["name"],
                source_type=r["source_type"],
                url_or_slug=r["url_or_slug"],
                enabled=bool(r["enabled"]),
                notes=r["notes"],
                last_synced_at=r["last_synced_at"],
                last_status=r["last_status"],
                last_error=r["last_error"],
                last_total_count=r["last_total_count"],
                last_new_count=r["last_new_count"],
                created_at=r["created_at"],
            )

    def create_source(self, name: str, source_type: str, url_or_slug: str, enabled: bool = True, notes: str = "") -> JobSource:
        now = utc_now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO sources (name, source_type, url_or_slug, enabled, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (name, source_type, url_or_slug, 1 if enabled else 0, notes, now),
            )
            sid = cur.lastrowid
        assert sid is not None
        src = self.get_source(sid)
        assert src is not None
        return src

    def update_source(self, source_id: int, **fields: object) -> JobSource | None:
        allowed = {"name", "source_type", "url_or_slug", "enabled", "notes", "last_synced_at", "last_status", "last_error", "last_total_count", "last_new_count"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return self.get_source(source_id)
        if "enabled" in updates:
            updates["enabled"] = 1 if updates["enabled"] else 0
        set_clause = ", ".join(f"{k}=?" for k in updates)
        params = [*updates.values(), source_id]
        with self.connect() as conn:
            conn.execute(f"UPDATE sources SET {set_clause} WHERE id=?", params)
        return self.get_source(source_id)

    def delete_source(self, source_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM sources WHERE id=?", (source_id,))
            return cur.rowcount > 0

    @staticmethod
    def _row_to_job(r: sqlite3.Row) -> JobRecord:
        return JobRecord(
            id=r["id"],
            fingerprint=r["fingerprint"],
            source_id=r["source_id"],
            source_name=r["source_name"],
            source_type=r["source_type"],
            company=r["company"],
            title=r["title"],
            domain=r["domain"],
            location=r["location"],
            experience_label=r["experience_label"],
            job_type=r["job_type"],
            discovery_status=r["discovery_status"],
            posted_at=r["posted_at"],
            first_seen_at=r["first_seen_at"],
            last_seen_at=r["last_seen_at"],
            apply_url=r["apply_url"],
            direct_ats_url=r["direct_ats_url"],
            direct_ats_provider=r["direct_ats_provider"],
            description=r["description"],
            skills_extracted=json.loads(r["skills_extracted_json"]),
            salary_raw=r["salary_raw"],
            salary_currency=r["salary_currency"],
            salary_min_lpa=r["salary_min_lpa"],
            salary_max_lpa=r["salary_max_lpa"],
            package_status=r["package_status"],
            package_note=r["package_note"],
            min_yoe_required=r["min_yoe_required"],
            max_yoe_required=r["max_yoe_required"],
            fresher_eligible=bool(r["fresher_eligible"]),
            fresher_reason=r["fresher_reason"],
            location_eligible=bool(r["location_eligible"]),
            location_reason=r["location_reason"],
            domain_eligible=bool(r["domain_eligible"]),
            domain_reason=r["domain_reason"],
            match_score=r["match_score"],
            matched_skills=json.loads(r["matched_skills_json"]),
            missing_skills=json.loads(r["missing_skills_json"]),
            rejection_reasons=json.loads(r["rejection_reasons_json"]),
            qualified_strict=bool(r["qualified_strict"]),
            qualified_undisclosed_review=bool(r["qualified_undisclosed_review"]),
            application_status=r["application_status"],
            last_application_error=r["last_application_error"],
            last_screenshot_url=r["last_screenshot_url"],
            applied_at=r["applied_at"],
        )

    def get_job(self, job_id: int) -> JobRecord | None:
        with self.connect() as conn:
            r = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            return self._row_to_job(r) if r else None

    def list_jobs(
        self,
        tab: str = "all",
        search: str = "",
        source_type: str = "",
        discovery: str = "",
        limit: int = 200,
        offset: int = 0,
    ) -> tuple[list[JobRecord], int]:
        where: list[str] = []
        params: list[object] = []

        if tab == "qualified":
            where.append("qualified_strict = 1")
        elif tab == "incoming":
            where.append("discovery_status = 'new_incoming'")
        elif tab == "undisclosed":
            where.append("qualified_undisclosed_review = 1")
        elif tab == "applied":
            where.append("application_status IN ('queued', 'staged', 'applied', 'needs_human_action', 'failed')")
        elif tab == "eligible_all":
            where.append("fresher_eligible = 1 AND location_eligible = 1 AND domain_eligible = 1")
        elif tab == "rejected":
            where.append("qualified_strict = 0 AND qualified_undisclosed_review = 0")

        if discovery in ("new_incoming", "present"):
            where.append("discovery_status = ?")
            params.append(discovery)

        if source_type:
            where.append("source_type = ?")
            params.append(source_type)

        if search.strip():
            q = f"%{search.strip()}%"
            where.append("(company LIKE ? OR title LIKE ? OR domain LIKE ? OR location LIKE ? OR skills_extracted_json LIKE ?)")
            params.extend([q, q, q, q, q])

        where_sql = f"WHERE {' AND '.join(where)}" if where else ""
        with self.connect() as conn:
            total = conn.execute(f"SELECT COUNT(*) AS c FROM jobs {where_sql}", params).fetchone()["c"]
            rows = conn.execute(
                f"""
                SELECT * FROM jobs {where_sql}
                ORDER BY qualified_strict DESC,
                         CASE WHEN discovery_status = 'new_incoming' THEN 0 ELSE 1 END,
                         match_score DESC,
                         COALESCE(posted_at, first_seen_at) DESC,
                         id DESC
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()
        return [self._row_to_job(r) for r in rows], total

    def list_applications(self, limit: int = 100) -> list[ApplicationAttempt]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM applications ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [
                ApplicationAttempt(
                    id=r["id"],
                    job_id=r["job_id"],
                    company=r["company"],
                    title=r["title"],
                    mode=r["mode"],
                    status=r["status"],
                    target_url=r["target_url"],
                    filled_fields=json.loads(r["filled_fields_json"]),
                    missing_required_fields=json.loads(r["missing_required_fields_json"]),
                    captcha_detected=bool(r["captcha_detected"]),
                    login_required=bool(r["login_required"]),
                    screenshot_url=r["screenshot_url"],
                    cover_letter=r["cover_letter"],
                    error_message=r["error_message"],
                    created_at=r["created_at"],
                    completed_at=r["completed_at"],
                )
                for r in rows
            ]

    def log_activity(self, level: str, category: str, message: str, meta: dict[str, object] | None = None) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO activity_logs (level, category, message, meta_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (level, category, message, json.dumps(meta or {}), utc_now_iso()),
            )

    def list_activity(self, limit: int = 60) -> list[dict[str, object]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM activity_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [
                {
                    "id": r["id"],
                    "level": r["level"],
                    "category": r["category"],
                    "message": r["message"],
                    "meta": json.loads(r["meta_json"]),
                    "created_at": r["created_at"],
                }
                for r in rows
            ]

    def get_stats(self, scheduler_running: bool = False) -> dict[str, object]:
        policy = self.get_policy()
        with self.connect() as conn:
            agg = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_jobs,
                    SUM(CASE WHEN discovery_status = 'new_incoming' THEN 1 ELSE 0 END) AS new_incoming_count,
                    SUM(CASE WHEN discovery_status = 'present' THEN 1 ELSE 0 END) AS present_count,
                    SUM(CASE WHEN fresher_eligible = 1 AND location_eligible = 1 AND domain_eligible = 1 THEN 1 ELSE 0 END) AS fresher_eligible_count,
                    SUM(CASE WHEN package_status = 'verified_gt_min' THEN 1 ELSE 0 END) AS verified_gt_min_count,
                    SUM(CASE WHEN qualified_strict = 1 THEN 1 ELSE 0 END) AS qualified_strict_count,
                    SUM(CASE WHEN qualified_undisclosed_review = 1 THEN 1 ELSE 0 END) AS undisclosed_high_match_count,
                    SUM(CASE WHEN application_status = 'staged' THEN 1 ELSE 0 END) AS staged_count,
                    SUM(CASE WHEN application_status = 'applied' THEN 1 ELSE 0 END) AS applied_count,
                    SUM(CASE WHEN application_status = 'needs_human_action' THEN 1 ELSE 0 END) AS needs_human_count,
                    SUM(CASE WHEN application_status = 'failed' THEN 1 ELSE 0 END) AS failed_count
                FROM jobs
                """
            ).fetchone()
            src_row = conn.execute(
                "SELECT COUNT(*) AS enabled_cnt, MAX(last_synced_at) AS last_sync_at FROM sources WHERE enabled = 1"
            ).fetchone()
        return {
            "total_jobs": agg["total_jobs"] or 0,
            "new_incoming_count": agg["new_incoming_count"] or 0,
            "present_count": agg["present_count"] or 0,
            "fresher_eligible_count": agg["fresher_eligible_count"] or 0,
            "verified_gt_min_count": agg["verified_gt_min_count"] or 0,
            "qualified_strict_count": agg["qualified_strict_count"] or 0,
            "undisclosed_high_match_count": agg["undisclosed_high_match_count"] or 0,
            "staged_count": agg["staged_count"] or 0,
            "applied_count": agg["applied_count"] or 0,
            "needs_human_count": agg["needs_human_count"] or 0,
            "failed_count": agg["failed_count"] or 0,
            "enabled_sources_count": src_row["enabled_cnt"] or 0,
            "last_sync_at": src_row["last_sync_at"],
            "scheduler_running": scheduler_running,
            "auto_apply_enabled": policy.auto_apply_enabled,
            "auto_apply_mode": policy.auto_apply_mode,
        }
