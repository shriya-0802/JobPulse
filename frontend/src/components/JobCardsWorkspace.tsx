import { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import {
  Briefcase,
  CheckCircle2,
  Clock,
  ExternalLink,
  MapPin,
  Play,
  ShieldCheck,
  Sparkles,
  XCircle,
} from 'lucide-react';
import { api } from '../api';
import type { ApplicationAttempt, JobRecord } from '../types';
import { CompanyMonogram, MatchGauge } from './MatchGauge';

interface JobCardsWorkspaceProps {
  jobs: JobRecord[];
  selectedJob: JobRecord | null;
  onSelectJob: (job: JobRecord) => void;
  onUpdated: (updatedJob?: JobRecord) => void;
  onNotify: (msg: string, tone: 'ok' | 'err' | 'info') => void;
  onQuickStage: (job: JobRecord) => void;
  busyJobId: number | null;
}

function formatPackage(job: JobRecord): string {
  if (job.salary_min_lpa !== null && job.salary_max_lpa !== null) {
    return job.salary_min_lpa === job.salary_max_lpa
      ? `${job.salary_min_lpa} LPA`
      : `${job.salary_min_lpa}–${job.salary_max_lpa} LPA`;
  }
  if (job.salary_min_lpa !== null) return `${job.salary_min_lpa}+ LPA`;
  return 'Salary not listed';
}

function humanAppStatus(status: string): string {
  if (status === 'staged') return 'Form Prepared';
  if (status === 'needs_human_action') return 'Needs Quick Review';
  if (status === 'applied') return 'Applied';
  return status.replace(/_/g, ' ');
}

export function JobCardsWorkspace({
  jobs,
  selectedJob,
  onSelectJob,
  onUpdated,
  onNotify,
  onQuickStage,
  busyJobId,
}: JobCardsWorkspaceProps) {
  const active = selectedJob && jobs.some((j) => j.id === selectedJob.id) ? selectedJob : jobs[0] ?? null;

  const [coverLetter, setCoverLetter] = useState('');
  const [minLpaInput, setMinLpaInput] = useState('');
  const [maxLpaInput, setMaxLpaInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [attemptResult, setAttemptResult] = useState<ApplicationAttempt | null>(null);

  useEffect(() => {
    if (!active) return;
    setAttemptResult(null);
    setMinLpaInput(active.salary_min_lpa !== null ? String(active.salary_min_lpa) : '');
    setMaxLpaInput(active.salary_max_lpa !== null ? String(active.salary_max_lpa) : '');
    void api
      .getJobDetail(active.id)
      .then((res) => setCoverLetter(res.suggested_cover_letter))
      .catch(() => setCoverLetter(''));
  }, [active]);

  async function handleApply(mode: 'stage_review' | 'live_submit') {
    if (!active) return;
    setBusy(true);
    try {
      const res = await api.applyToJob(active.id, mode, coverLetter);
      setAttemptResult(res);
      onNotify(
        `${active.company} (${active.title}): ${res.status}${res.error_message ? ` — ${res.error_message}` : ''}`,
        res.status === 'applied' || res.status === 'staged' ? 'ok' : 'info',
      );
      onUpdated();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Application failed', 'err');
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveCtc(e: React.FormEvent) {
    e.preventDefault();
    if (!active) return;
    const minV = Number(minLpaInput);
    const maxV = maxLpaInput.trim() ? Number(maxLpaInput) : minV;
    if (Number.isNaN(minV) || minV < 0 || Number.isNaN(maxV) || maxV < minV) {
      onNotify('Enter valid salary numbers in LPA (Max must be at least Min)', 'err');
      return;
    }
    setBusy(true);
    try {
      const updated = await api.setJobCtc(active.id, minV, maxV);
      onNotify(`Saved salary for ${active.company}: ${minV}–${maxV} LPA`, 'ok');
      onUpdated(updated);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Could not update salary', 'err');
    } finally {
      setBusy(false);
    }
  }

  async function handleSkip() {
    if (!active) return;
    setBusy(true);
    try {
      await api.skipJob(active.id);
      onNotify(`Skipped ${active.company} — ${active.title}`, 'info');
      onUpdated();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Skip failed', 'err');
    } finally {
      setBusy(false);
    }
  }

  if (jobs.length === 0) {
    return null;
  }

  return (
    <div className="master-detail-grid">
      <div className="cards-feed" role="list" aria-label="Job Listings">
        {jobs.map((job, idx) => {
          const isSelected = active?.id === job.id;
          const eligOk = job.fresher_eligible && job.location_eligible && job.domain_eligible;
          const pkgTone =
            job.package_status === 'verified_gt_min'
              ? 'ok'
              : job.package_status === 'below_or_equal_min'
                ? 'err'
                : 'warn';

          return (
            <motion.article
              key={job.id}
              role="listitem"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.25, delay: Math.min(idx * 0.03, 0.24) }}
              whileHover={{ y: -2 }}
              className={`job-card ${isSelected ? 'selected' : ''}`}
              onClick={() => onSelectJob(job)}
            >
              <div className="job-card-head">
                <div className="job-card-company">
                  <CompanyMonogram company={job.company} />
                  <div>
                    <div className="job-card-title-row">
                      <h3>{job.title}</h3>
                      {job.discovery_status === 'new_incoming' && (
                        <span className="badge info">
                          <Sparkles size={11} aria-hidden="true" />
                          NEW
                        </span>
                      )}
                    </div>
                    <div className="job-card-sub">
                      <strong>{job.company}</strong>
                      <span>&middot;</span>
                      <span className="inline-meta">
                        <MapPin size={12} aria-hidden="true" />
                        {job.location || 'India'}
                      </span>
                      <span>&middot;</span>
                      <span className="inline-meta">
                        <Briefcase size={12} aria-hidden="true" />
                        {job.job_type === 'internship' ? 'Internship' : 'Full-Time'}
                      </span>
                    </div>
                  </div>
                </div>
                <MatchGauge score={job.match_score} />
              </div>

              <div className="job-card-badges">
                <span className={`badge ${pkgTone}`}>
                  {job.package_status === 'verified_gt_min' ? (
                    <CheckCircle2 size={12} aria-hidden="true" />
                  ) : job.package_status === 'below_or_equal_min' ? (
                    <XCircle size={12} aria-hidden="true" />
                  ) : (
                    <Clock size={12} aria-hidden="true" />
                  )}
                  {formatPackage(job)}
                </span>
                <span className={`badge ${eligOk ? 'ok' : 'err'}`}>
                  {eligOk ? <CheckCircle2 size={12} aria-hidden="true" /> : <XCircle size={12} aria-hidden="true" />}
                  {eligOk ? 'Fresher Friendly' : 'Experience / Location Mismatch'}
                </span>
                {job.direct_ats_provider && (
                  <span className="badge info">Direct Application</span>
                )}
                {job.application_status !== 'not_applied' && (
                  <span
                    className={`badge ${
                      job.application_status === 'applied'
                        ? 'ok'
                        : job.application_status === 'staged' || job.application_status === 'queued'
                          ? 'info'
                          : job.application_status === 'needs_human_action' || job.application_status === 'failed'
                            ? 'warn'
                            : ''
                    }`}
                  >
                    {humanAppStatus(job.application_status)}
                  </span>
                )}
              </div>

              {job.matched_skills.length > 0 && (
                <div className="skill-tags">
                  {job.matched_skills.slice(0, 6).map((s) => (
                    <span key={s} className="skill-tag">
                      {s}
                    </span>
                  ))}
                </div>
              )}

              <div className="job-card-footer" onClick={(e) => e.stopPropagation()}>
                <span className="hint">
                  {job.source_name}
                  {job.posted_at ? ` · ${job.posted_at}` : ''}
                </span>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.4rem' }}>
                  <button
                    type="button"
                    className="subtle-btn"
                    onClick={() => onSelectJob(job)}
                  >
                    Details
                  </button>
                  <a
                    href={job.direct_ats_url ?? job.apply_url}
                    target="_blank"
                    rel="noreferrer"
                    className="btn-link subtle-btn"
                    title="Open official application page in new tab"
                  >
                    Open <ExternalLink size={12} aria-hidden="true" />
                  </a>
                  <button
                    type="button"
                    className="primary compact-primary"
                    disabled={busyJobId === job.id || job.application_status === 'applied'}
                    onClick={() => onQuickStage(job)}
                  >
                    {busyJobId === job.id
                      ? 'Applying…'
                      : job.application_status === 'applied'
                        ? 'Applied'
                        : 'Apply Now'}
                  </button>
                </div>
              </div>
            </motion.article>
          );
        })}
      </div>

      <aside className="inspector-pane" aria-label="Selected Job Details">
        <AnimatePresence mode="wait">
          {active && (
            <motion.div
              key={active.id}
              initial={{ opacity: 0, x: 8 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: -6 }}
              transition={{ duration: 0.18 }}
              className="inspector-card"
            >
              <div className="inspector-header">
                <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'center' }}>
                  <CompanyMonogram company={active.company} />
                  <div>
                    <h2 style={{ margin: 0, fontSize: '1.1rem' }}>{active.title}</h2>
                    <div className="hint">
                      {active.company} &middot; {active.location} &middot; {active.source_name}
                    </div>
                  </div>
                </div>
                <MatchGauge score={active.match_score} />
              </div>

              <div className="audit-grid">
                <div className={`audit-tile ${active.fresher_eligible ? 'ok' : 'err'}`}>
                  <span>Experience Fit</span>
                  <strong>{active.fresher_eligible ? 'Fresher Ready' : 'Not Eligible'}</strong>
                  <small>{active.fresher_reason}</small>
                </div>
                <div className={`audit-tile ${active.package_status === 'verified_gt_min' ? 'ok' : active.package_status === 'below_or_equal_min' ? 'err' : 'warn'}`}>
                  <span>Salary</span>
                  <strong>{formatPackage(active)}</strong>
                  <small>{active.package_status === 'undisclosed' ? 'Not mentioned in job post' : active.package_note}</small>
                </div>
                <div className={`audit-tile ${active.location_eligible ? 'ok' : 'err'}`}>
                  <span>Location</span>
                  <strong>{active.location_eligible ? 'Matches' : 'Outside Area'}</strong>
                  <small>{active.location_reason}</small>
                </div>
                <div className={`audit-tile ${active.domain_eligible ? 'ok' : 'err'}`}>
                  <span>Field</span>
                  <strong>{active.domain_eligible ? 'Software / Tech' : 'Other Field'}</strong>
                  <small>{active.domain_reason}</small>
                </div>
              </div>

              <form className="ctc-inline-form" onSubmit={handleSaveCtc}>
                <div className="field" style={{ flex: '1 1 90px' }}>
                  <label htmlFor="insp-ctc-min">Known Salary (Min LPA)</label>
                  <input
                    id="insp-ctc-min"
                    type="number"
                    step="0.1"
                    min="0"
                    placeholder="e.g. 12"
                    value={minLpaInput}
                    onChange={(e) => setMinLpaInput(e.target.value)}
                    required
                  />
                </div>
                <div className="field" style={{ flex: '1 1 90px' }}>
                  <label htmlFor="insp-ctc-max">Max (LPA)</label>
                  <input
                    id="insp-ctc-max"
                    type="number"
                    step="0.1"
                    min="0"
                    placeholder="e.g. 18"
                    value={maxLpaInput}
                    onChange={(e) => setMaxLpaInput(e.target.value)}
                  />
                </div>
                <button type="submit" disabled={busy}>
                  Save Salary
                </button>
              </form>

              <div className="field">
                <label htmlFor="insp-cover">Personalized Cover Letter</label>
                <textarea
                  id="insp-cover"
                  rows={5}
                  value={coverLetter}
                  onChange={(e) => setCoverLetter(e.target.value)}
                />
              </div>

              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
                <button
                  type="button"
                  className="primary"
                  disabled={busy || active.application_status === 'applied'}
                  onClick={() => void handleApply('live_submit')}
                >
                  <Play size={15} aria-hidden="true" />
                  {busy ? 'Applying…' : active.application_status === 'applied' ? 'Applied' : 'Apply Now'}
                </button>
                <a
                  href={active.direct_ats_url ?? active.apply_url}
                  target="_blank"
                  rel="noreferrer"
                  className="btn-link"
                >
                  Open Apply Page <ExternalLink size={14} aria-hidden="true" />
                </a>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleApply('stage_review')}
                >
                  <ShieldCheck size={15} aria-hidden="true" />
                  Prepare Only
                </button>
                <button type="button" className="danger" disabled={busy} onClick={() => void handleSkip()}>
                  Skip
                </button>
              </div>

              {attemptResult && (
                <div className="attempt-preview">
                  <div style={{ fontWeight: 700, fontSize: '0.85rem' }}>
                    Status: {humanAppStatus(attemptResult.status)}
                  </div>
                  {attemptResult.error_message && (
                    <div className="hint" style={{ color: 'var(--amber-fg)' }}>
                      {attemptResult.error_message}
                    </div>
                  )}
                  {attemptResult.screenshot_url && (
                    <img
                      src={attemptResult.screenshot_url}
                      alt={`Screenshot for ${active.company}`}
                      className="screenshot-img"
                      style={{ marginTop: '0.5rem' }}
                    />
                  )}
                </div>
              )}
            </motion.div>
          )}
        </AnimatePresence>
      </aside>
    </div>
  );
}
