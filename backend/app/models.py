from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class InternshipItem(BaseModel):
    role: str
    company: str
    location: str = ""
    duration: str = ""
    highlights: list[str] = Field(default_factory=list)


class ProjectItem(BaseModel):
    name: str
    stack: list[str] = Field(default_factory=list)
    highlights: list[str] = Field(default_factory=list)


class CandidateProfile(BaseModel):
    full_name: str = "Shriya Mohanty"
    headline: str = "Software Engineer — Java Spring Boot — Python — JavaScript — AI/LLM Integration — AWS"
    email: str = "shriya.mohanty082004@gmail.com"
    phone: str = "+91-6377575469"
    location: str = "Bengaluru, Karnataka, India"
    preferred_locations: list[str] = Field(
        default_factory=lambda: ["Bengaluru", "Bangalore", "Karnataka", "India", "Remote", "Hybrid"]
    )
    degree: str = "Bachelor of Technology (B.Tech), Computer Science and Engineering"
    college: str = "Vellore Institute of Technology, Chennai"
    graduation_year: int = 2026
    cgpa: str = "8.23/10"
    full_time_yoe: float = 0.0
    internship_count: int = 2
    internships: list[InternshipItem] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    target_roles: list[str] = Field(
        default_factory=lambda: [
            "Software Engineer",
            "Software Development Engineer",
            "SDE",
            "Backend Engineer",
            "Full Stack Engineer",
            "Frontend Engineer",
            "AI Engineer",
            "LLM Engineer",
            "Machine Learning Engineer",
            "Data Analyst",
            "Data & AI Engineer",
            "Associate Software Engineer",
            "Cloud Engineer",
            "Graduate Engineer Trainee",
        ]
    )
    linkedin_url: str = "https://www.linkedin.com/in/shriya-mohanty-513502278"
    github_url: str = ""
    leetcode_url: str = ""
    portfolio_url: str = ""
    resume_path: str = ""
    work_authorization: str = "Authorized to work in India without sponsorship"
    requires_sponsorship: bool = False
    willing_to_relocate: bool = True
    notice_period: str = "Immediate / 2026 Graduate"
    expected_ctc_lpa: str = "9 - 14 LPA"
    custom_qa: dict[str, str] = Field(default_factory=dict)


class FilterPolicy(BaseModel):
    min_package_lpa: float = Field(default=8.0, ge=0.0, le=200.0)
    strict_greater_than: bool = True
    require_fresher_0_yoe: bool = True
    allow_internships: bool = True
    allow_undisclosed_ctc_auto_apply: bool = False
    allow_range_overlap_ctc: bool = False
    require_india_or_remote: bool = True
    min_match_score: int = Field(default=55, ge=0, le=100)
    auto_apply_enabled: bool = True
    auto_apply_mode: Literal["stage_review", "live_submit"] = "live_submit"
    max_applications_per_cycle: int = Field(default=5, ge=1, le=50)
    poll_interval_seconds: int = Field(default=120, ge=30, le=86400)
    excluded_companies: list[str] = Field(default_factory=list)


SourceType = Literal[
    "google_sheet",
    "greenhouse",
    "lever",
    "ashby",
    "remotive",
    "arbeitnow",
    "himalayas",
    "jobfound",
    "instahyre",
    "unstop",
    "internshala",
    "json_feed",
    "rss_feed",
    "webhook",
]


class JobSourceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    source_type: SourceType
    url_or_slug: str = Field(..., min_length=1, max_length=1000)
    enabled: bool = True
    notes: str = ""

    @field_validator("url_or_slug")
    @classmethod
    def strip_value(cls, v: str) -> str:
        return v.strip()


class JobSourceUpdate(BaseModel):
    name: str | None = None
    enabled: bool | None = None
    url_or_slug: str | None = None
    notes: str | None = None


class JobSource(BaseModel):
    id: int
    name: str
    source_type: SourceType
    url_or_slug: str
    enabled: bool
    notes: str = ""
    last_synced_at: str | None = None
    last_status: str = "never"
    last_error: str | None = None
    last_total_count: int = 0
    last_new_count: int = 0
    created_at: str


class ManualJobIngestRequest(BaseModel):
    company: str = Field(..., min_length=1, max_length=200)
    title: str = Field(..., min_length=1, max_length=300)
    location: str = "Bengaluru, India"
    domain: str = "Software engineering"
    experience_label: str = "Entry level"
    salary_text: str = ""
    description: str = ""
    apply_url: str = Field(..., min_length=1, max_length=1000)
    posted_at: str | None = None
    source_name: str = "Incoming Feed"
    skills: list[str] = Field(default_factory=list)


class FlexibleWebhookJobRequest(BaseModel):
    company: str = ""
    title: str = ""
    location: str = ""
    domain: str = "Software engineering"
    experience_label: str = "Entry level"
    salary_text: str = ""
    salary: str = ""
    description: str = ""
    apply_url: str = ""
    url: str = ""
    link: str = ""
    subject: str = ""
    body: str = ""
    raw_text: str = ""
    page_title: str = ""
    posted_at: str | None = None
    source_name: str = "Instant Push Webhook"
    skills: list[str] = Field(default_factory=list)
    jobs: list[dict[str, Any]] | None = None


class JobCtcOverrideRequest(BaseModel):
    salary_min_lpa: float = Field(..., ge=0.0, le=500.0)
    salary_max_lpa: float | None = Field(default=None, ge=0.0, le=500.0)
    salary_raw: str | None = None


class ApplyRequest(BaseModel):
    mode: Literal["stage_review", "live_submit"] | None = None
    custom_cover_letter: str | None = None


class JobRecord(BaseModel):
    id: int
    fingerprint: str
    source_id: int | None = None
    source_name: str
    source_type: str
    company: str
    title: str
    domain: str = ""
    location: str = ""
    experience_label: str = ""
    job_type: Literal["full_time", "internship"] = "full_time"
    discovery_status: Literal["new_incoming", "present"] = "present"
    posted_at: str | None = None
    first_seen_at: str
    last_seen_at: str
    apply_url: str
    direct_ats_url: str | None = None
    direct_ats_provider: str | None = None
    description: str = ""
    skills_extracted: list[str] = Field(default_factory=list)
    salary_raw: str = ""
    salary_currency: str = ""
    salary_min_lpa: float | None = None
    salary_max_lpa: float | None = None
    package_status: Literal[
        "verified_gt_min",
        "range_overlaps_min",
        "below_or_equal_min",
        "undisclosed",
    ] = "undisclosed"
    package_note: str = ""
    min_yoe_required: float | None = None
    max_yoe_required: float | None = None
    fresher_eligible: bool = False
    fresher_reason: str = ""
    location_eligible: bool = False
    location_reason: str = ""
    domain_eligible: bool = False
    domain_reason: str = ""
    match_score: int = 0
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    rejection_reasons: list[str] = Field(default_factory=list)
    qualified_strict: bool = False
    qualified_undisclosed_review: bool = False
    application_status: Literal[
        "not_applied",
        "queued",
        "staged",
        "applied",
        "needs_human_action",
        "failed",
        "skipped",
    ] = "not_applied"
    last_application_error: str | None = None
    last_screenshot_url: str | None = None
    applied_at: str | None = None


class ApplicationAttempt(BaseModel):
    id: int
    job_id: int
    company: str
    title: str
    mode: Literal["stage_review", "live_submit"]
    status: str
    target_url: str
    filled_fields: dict[str, Any] = Field(default_factory=dict)
    missing_required_fields: list[str] = Field(default_factory=list)
    captcha_detected: bool = False
    login_required: bool = False
    screenshot_url: str | None = None
    cover_letter: str = ""
    error_message: str | None = None
    created_at: str
    completed_at: str | None = None


class DashboardStats(BaseModel):
    total_jobs: int
    new_incoming_count: int
    present_count: int
    fresher_eligible_count: int
    verified_gt_min_count: int
    qualified_strict_count: int
    undisclosed_high_match_count: int
    staged_count: int
    applied_count: int
    needs_human_count: int
    failed_count: int
    enabled_sources_count: int
    last_sync_at: str | None = None
    scheduler_running: bool = False
    auto_apply_enabled: bool = False
    auto_apply_mode: str = "stage_review"
