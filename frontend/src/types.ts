export interface InternshipItem {
  role: string;
  company: string;
  location: string;
  duration: string;
  highlights: string[];
}

export interface ProjectItem {
  name: string;
  stack: string[];
  highlights: string[];
}

export interface CandidateProfile {
  full_name: string;
  headline: string;
  email: string;
  phone: string;
  location: string;
  preferred_locations: string[];
  degree: string;
  college: string;
  graduation_year: number;
  cgpa: string;
  full_time_yoe: number;
  internship_count: number;
  internships: InternshipItem[];
  skills: string[];
  projects: ProjectItem[];
  certifications: string[];
  target_roles: string[];
  linkedin_url: string;
  github_url: string;
  leetcode_url: string;
  portfolio_url: string;
  resume_path: string;
  work_authorization: string;
  requires_sponsorship: boolean;
  willing_to_relocate: boolean;
  notice_period: string;
  expected_ctc_lpa: string;
  custom_qa: Record<string, string>;
}

export interface FilterPolicy {
  min_package_lpa: number;
  strict_greater_than: boolean;
  require_fresher_0_yoe: boolean;
  allow_internships: boolean;
  allow_undisclosed_ctc_auto_apply: boolean;
  allow_range_overlap_ctc: boolean;
  require_india_or_remote: boolean;
  min_match_score: number;
  auto_apply_enabled: boolean;
  auto_apply_mode: 'stage_review' | 'live_submit';
  max_applications_per_cycle: number;
  poll_interval_seconds: number;
  excluded_companies: string[];
}

export type SourceType =
  | 'google_sheet'
  | 'greenhouse'
  | 'lever'
  | 'ashby'
  | 'remotive'
  | 'himalayas'
  | 'arbeitnow'
  | 'jobfound'
  | 'instahyre'
  | 'unstop'
  | 'internshala'
  | 'json_feed'
  | 'rss_feed'
  | 'webhook';

export interface JobSource {
  id: number;
  name: string;
  source_type: SourceType;
  url_or_slug: string;
  enabled: boolean;
  notes: string;
  last_synced_at: string | null;
  last_status: string;
  last_error: string | null;
  last_total_count: number;
  last_new_count: number;
  created_at: string;
}

export interface JobRecord {
  id: number;
  fingerprint: string;
  source_id: number | null;
  source_name: string;
  source_type: string;
  company: string;
  title: string;
  domain: string;
  location: string;
  experience_label: string;
  job_type: 'full_time' | 'internship';
  discovery_status: 'new_incoming' | 'present';
  posted_at: string | null;
  first_seen_at: string;
  last_seen_at: string;
  apply_url: string;
  direct_ats_url: string | null;
  direct_ats_provider: string | null;
  description: string;
  skills_extracted: string[];
  salary_raw: string;
  salary_currency: string;
  salary_min_lpa: number | null;
  salary_max_lpa: number | null;
  package_status: 'verified_gt_min' | 'range_overlaps_min' | 'below_or_equal_min' | 'undisclosed';
  package_note: string;
  min_yoe_required: number | null;
  max_yoe_required: number | null;
  fresher_eligible: boolean;
  fresher_reason: string;
  location_eligible: boolean;
  location_reason: string;
  domain_eligible: boolean;
  domain_reason: string;
  match_score: number;
  matched_skills: string[];
  missing_skills: string[];
  rejection_reasons: string[];
  qualified_strict: boolean;
  qualified_undisclosed_review: boolean;
  application_status:
    | 'not_applied'
    | 'queued'
    | 'staged'
    | 'applied'
    | 'needs_human_action'
    | 'failed'
    | 'skipped';
  last_application_error: string | null;
  last_screenshot_url: string | null;
  applied_at: string | null;
}

export interface ApplicationAttempt {
  id: number;
  job_id: number;
  company: string;
  title: string;
  mode: 'stage_review' | 'live_submit';
  status: string;
  target_url: string;
  filled_fields: Record<string, string>;
  missing_required_fields: string[];
  captcha_detected: boolean;
  login_required: boolean;
  screenshot_url: string | null;
  cover_letter: string;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface ActivityEntry {
  id: number;
  level: string;
  category: string;
  message: string;
  meta: Record<string, unknown>;
  created_at: string;
}

export interface DashboardStats {
  total_jobs: number;
  new_incoming_count: number;
  present_count: number;
  fresher_eligible_count: number;
  verified_gt_min_count: number;
  qualified_strict_count: number;
  undisclosed_high_match_count: number;
  staged_count: number;
  applied_count: number;
  needs_human_count: number;
  failed_count: number;
  enabled_sources_count: number;
  last_sync_at: string | null;
  scheduler_running: boolean;
  auto_apply_enabled: boolean;
  auto_apply_mode: string;
}

export type DashboardTab =
  | 'qualified'
  | 'incoming'
  | 'undisclosed'
  | 'applications'
  | 'all'
  | 'sources'
  | 'profile';
