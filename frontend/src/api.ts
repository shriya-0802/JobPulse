import type {
  ActivityEntry,
  ApplicationAttempt,
  CandidateProfile,
  DashboardStats,
  FilterPolicy,
  JobRecord,
  JobSource,
  SourceType,
} from './types';

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // ignore non-json body
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export const api = {
  getStats: () => requestJson<DashboardStats>('/api/stats'),
  getProfile: () => requestJson<CandidateProfile>('/api/profile'),
  updateProfile: (profile: CandidateProfile) =>
    requestJson<CandidateProfile>('/api/profile', {
      method: 'PUT',
      body: JSON.stringify(profile),
    }),
  uploadResume: async (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    const res = await fetch('/api/profile/resume', { method: 'POST', body: fd });
    if (!res.ok) {
      const body = (await res.json().catch(() => ({}))) as { detail?: string };
      throw new Error(body.detail ?? `Upload failed (${res.status})`);
    }
    return (await res.json()) as { resume_path: string; parsed: Record<string, unknown> };
  },
  getPolicy: () => requestJson<FilterPolicy>('/api/policy'),
  updatePolicy: (policy: FilterPolicy) =>
    requestJson<FilterPolicy>('/api/policy', {
      method: 'PUT',
      body: JSON.stringify(policy),
    }),
  listSources: () => requestJson<JobSource[]>('/api/sources'),
  createSource: (payload: {
    name: string;
    source_type: SourceType;
    url_or_slug: string;
    enabled: boolean;
    notes: string;
  }) =>
    requestJson<JobSource>('/api/sources', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateSource: (id: number, payload: Partial<Pick<JobSource, 'name' | 'enabled' | 'url_or_slug' | 'notes'>>) =>
    requestJson<JobSource>(`/api/sources/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteSource: (id: number) =>
    requestJson<{ deleted: boolean }>(`/api/sources/${id}`, { method: 'DELETE' }),
  syncAll: () =>
    requestJson<{
      sources_synced: number;
      total_processed: number;
      new_discovered: number;
      qualified_new_ids: number[];
      errors: Array<{ source: string; error: string }>;
    }>('/api/sync', { method: 'POST' }),
  syncSource: (id: number) =>
    requestJson<{
      sources_synced: number;
      total_processed: number;
      new_discovered: number;
    }>(`/api/sources/${id}/sync`, { method: 'POST' }),
  listJobs: (params: {
    tab: string;
    search?: string;
    source_type?: string;
    discovery?: string;
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    qs.set('tab', params.tab);
    if (params.search) qs.set('search', params.search);
    if (params.source_type) qs.set('source_type', params.source_type);
    if (params.discovery) qs.set('discovery', params.discovery);
    qs.set('limit', String(params.limit ?? 150));
    qs.set('offset', String(params.offset ?? 0));
    return requestJson<{ total: number; items: JobRecord[] }>(`/api/jobs?${qs.toString()}`);
  },
  getJobDetail: (id: number) =>
    requestJson<{ job: JobRecord; suggested_cover_letter: string }>(`/api/jobs/${id}`),
  ingestJob: (payload: {
    company: string;
    title: string;
    location: string;
    domain: string;
    experience_label: string;
    salary_text: string;
    description: string;
    apply_url: string;
    source_name: string;
  }) =>
    requestJson<{ processed: number; new: number; qualified_new_ids: number[] }>('/api/jobs/ingest', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  pushWebhook: (payload: {
    raw_text?: string;
    subject?: string;
    body?: string;
    apply_url?: string;
    source_name?: string;
  }) =>
    requestJson<{
      processed: number;
      new: number;
      qualified_new_ids: number[];
      arrivals: Array<{
        id: number | null;
        company: string;
        title: string;
        location: string;
        salary_raw: string;
        match_score?: number;
        qualified_strict?: boolean;
      }>;
    }>('/api/webhooks/incoming', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  setJobCtc: (id: number, minLpa: number, maxLpa?: number) =>
    requestJson<JobRecord>(`/api/jobs/${id}/ctc`, {
      method: 'POST',
      body: JSON.stringify({ salary_min_lpa: minLpa, salary_max_lpa: maxLpa ?? minLpa }),
    }),
  applyToJob: (id: number, mode: 'stage_review' | 'live_submit', customCoverLetter?: string) =>
    requestJson<ApplicationAttempt>(`/api/jobs/${id}/apply`, {
      method: 'POST',
      body: JSON.stringify({ mode, custom_cover_letter: customCoverLetter }),
    }),
  skipJob: (id: number) =>
    requestJson<{ id: number; application_status: string }>(`/api/jobs/${id}/skip`, { method: 'POST' }),
  runAutomationCycle: () =>
    requestJson<{ processed: number; results: Array<{ job_id: number; status: string }> }>('/api/automation/run', {
      method: 'POST',
    }),
  listApplications: () => requestJson<ApplicationAttempt[]>('/api/applications'),
  listActivity: () => requestJson<ActivityEntry[]>('/api/activity'),
};
