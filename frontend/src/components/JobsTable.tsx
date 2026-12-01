import { useMemo, useState } from 'react';
import { ArrowDown, ArrowUp, ArrowUpDown, CheckCircle2, Clock, ExternalLink, Sparkles, XCircle } from 'lucide-react';
import type { JobRecord } from '../types';
import { CompanyMonogram, MatchGauge } from './MatchGauge';

type SortKey = 'company' | 'title' | 'package' | 'match_score' | 'posted' | 'status';

interface JobsTableProps {
  jobs: JobRecord[];
  total: number;
  caption: string;
  onInspect: (job: JobRecord) => void;
  onQuickStage: (job: JobRecord) => void;
  busyJobId: number | null;
}

const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' });

function packageSortValue(job: JobRecord): number {
  if (job.salary_min_lpa !== null) return job.salary_min_lpa;
  if (job.salary_max_lpa !== null) return job.salary_max_lpa;
  return -1;
}

function formatPackage(job: JobRecord): string {
  if (job.salary_min_lpa !== null && job.salary_max_lpa !== null) {
    if (job.salary_min_lpa === job.salary_max_lpa) {
      return `${job.salary_min_lpa} LPA`;
    }
    return `${job.salary_min_lpa}–${job.salary_max_lpa} LPA`;
  }
  if (job.salary_min_lpa !== null) return `${job.salary_min_lpa}+ LPA`;
  return 'Not listed';
}

function humanAppStatus(status: string): string {
  if (status === 'staged') return 'Form Prepared';
  if (status === 'needs_human_action') return 'Needs Review';
  if (status === 'applied') return 'Applied';
  return status.replace(/_/g, ' ');
}

export function JobsTable({
  jobs,
  total,
  caption,
  onInspect,
  onQuickStage,
  busyJobId,
}: JobsTableProps) {
  const [sortKey, setSortKey] = useState<SortKey>('match_score');
  const [sortDir, setSortDir] = useState<'ascending' | 'descending'>('descending');
  const [sortAnnouncement, setSortAnnouncement] = useState('');

  const sortedJobs = useMemo(() => {
    const factor = sortDir === 'ascending' ? 1 : -1;
    return [...jobs].sort((a, b) => {
      if (sortKey === 'match_score') {
        return factor * (a.match_score - b.match_score);
      }
      if (sortKey === 'package') {
        return factor * (packageSortValue(a) - packageSortValue(b));
      }
      if (sortKey === 'company') {
        return factor * collator.compare(a.company, b.company);
      }
      if (sortKey === 'title') {
        return factor * collator.compare(a.title, b.title);
      }
      if (sortKey === 'posted') {
        return factor * collator.compare(a.posted_at ?? a.first_seen_at, b.posted_at ?? b.first_seen_at);
      }
      return factor * collator.compare(a.application_status, b.application_status);
    });
  }, [jobs, sortKey, sortDir]);

  function handleSort(key: SortKey, label: string) {
    const nextDir: 'ascending' | 'descending' =
      sortKey === key ? (sortDir === 'ascending' ? 'descending' : 'ascending') : 'ascending';
    setSortKey(key);
    setSortDir(nextDir);
    setSortAnnouncement(`Sorted by ${label}, ${nextDir}, ${jobs.length} rows`);
  }

  function renderSortIcon(key: SortKey) {
    if (sortKey !== key) return <ArrowUpDown size={14} aria-hidden="true" />;
    return sortDir === 'ascending' ? <ArrowUp size={14} aria-hidden="true" /> : <ArrowDown size={14} aria-hidden="true" />;
  }

  return (
    <>
      <div role="status" className="visually-hidden">
        {sortAnnouncement}
      </div>
      <div tabIndex={0} role="region" aria-labelledby="jobs-table-caption" className="table-wrapper">
        <table className="jobs-table">
          <caption id="jobs-table-caption">
            {caption} — showing {sortedJobs.length} of {total} matching roles
          </caption>
          <thead>
            <tr>
              <th scope="col" aria-sort={sortKey === 'company' ? sortDir : undefined}>
                <button type="button" onClick={() => handleSort('company', 'Company')}>
                  <span>Company</span>
                  {renderSortIcon('company')}
                </button>
              </th>
              <th scope="col" aria-sort={sortKey === 'title' ? sortDir : undefined}>
                <button type="button" onClick={() => handleSort('title', 'Role')}>
                  <span>Role &amp; Skills</span>
                  {renderSortIcon('title')}
                </button>
              </th>
              <th scope="col" aria-sort={sortKey === 'package' ? sortDir : undefined}>
                <button type="button" onClick={() => handleSort('package', 'Salary')}>
                  <span>Salary</span>
                  {renderSortIcon('package')}
                </button>
              </th>
              <th scope="col">Eligibility</th>
              <th scope="col" aria-sort={sortKey === 'match_score' ? sortDir : undefined}>
                <button type="button" onClick={() => handleSort('match_score', 'Match')}>
                  <span>Match</span>
                  {renderSortIcon('match_score')}
                </button>
              </th>
              <th scope="col" aria-sort={sortKey === 'status' ? sortDir : undefined}>
                <button type="button" onClick={() => handleSort('status', 'Status')}>
                  <span>Status</span>
                  {renderSortIcon('status')}
                </button>
              </th>
              <th scope="col">Actions</th>
            </tr>
          </thead>
          <tbody>
            {sortedJobs.length === 0 ? (
              <tr>
                <td colSpan={7} style={{ textAlign: 'center', padding: '2rem' }}>
                  No jobs match this view right now. Try refreshing your job feeds or checking <strong>Matches</strong> for roles needing salary info.
                </td>
              </tr>
            ) : (
              sortedJobs.map((job) => {
                const targetUrl = job.direct_ats_url ?? job.apply_url;
                const pkgTone =
                  job.package_status === 'verified_gt_min'
                    ? 'ok'
                    : job.package_status === 'below_or_equal_min'
                      ? 'err'
                      : 'warn';
                const eligOk = job.fresher_eligible && job.location_eligible && job.domain_eligible;

                return (
                  <tr key={job.id}>
                    <th scope="row">
                      <div className="company-cell">
                        <CompanyMonogram company={job.company} />
                        <div>
                          <div>{job.company}</div>
                          <div className="hint">{job.location || 'India'}</div>
                          <div className="hint">{job.source_name}</div>
                        </div>
                      </div>
                    </th>
                    <td>
                      <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.4rem' }}>
                        <span style={{ fontWeight: 600 }}>{job.title}</span>
                        <span className={`badge ${job.discovery_status === 'new_incoming' ? 'info' : ''}`}>
                          {job.discovery_status === 'new_incoming' && <Sparkles size={12} aria-hidden="true" />}
                          {job.discovery_status === 'new_incoming' ? 'NEW' : 'Present'}
                        </span>
                      </div>
                      <div className="hint" style={{ maxInlineSize: '36ch' }}>
                        {(job.domain || 'Software').split(',')[0]} &middot;{' '}
                        {job.job_type === 'internship' ? 'Internship' : 'Full-Time'}
                        {job.posted_at ? ` · ${job.posted_at}` : ''}
                      </div>
                      {job.matched_skills.length > 0 && (
                        <div className="skill-tags">
                          {job.matched_skills.slice(0, 5).map((s) => (
                            <span key={s} className="skill-tag">
                              {s}
                            </span>
                          ))}
                        </div>
                      )}
                      {job.rejection_reasons.length > 0 && !job.qualified_strict && (
                        <div className="hint" style={{ color: 'var(--rose-fg)', marginTop: '0.2rem' }}>
                          {job.rejection_reasons[0]}
                        </div>
                      )}
                    </td>
                    <td data-value={packageSortValue(job)}>
                      <span className={`badge ${pkgTone}`}>
                        {job.package_status === 'verified_gt_min' && <CheckCircle2 size={13} aria-hidden="true" />}
                        {job.package_status === 'below_or_equal_min' && <XCircle size={13} aria-hidden="true" />}
                        {job.package_status !== 'verified_gt_min' &&
                          job.package_status !== 'below_or_equal_min' && <Clock size={13} aria-hidden="true" />}
                        {formatPackage(job)}
                      </span>
                      {job.salary_raw && <div className="hint" style={{ marginTop: '0.2rem' }}>{job.salary_raw}</div>}
                    </td>
                    <td>
                      <span className={`badge ${eligOk ? 'ok' : 'err'}`}>
                        {eligOk ? <CheckCircle2 size={13} aria-hidden="true" /> : <XCircle size={13} aria-hidden="true" />}
                        {eligOk ? 'Fresher OK' : 'Filtered'}
                      </span>
                      <div className="hint" style={{ marginTop: '0.2rem', maxInlineSize: '20ch' }}>
                        {eligOk ? job.fresher_reason : job.rejection_reasons[0] ?? job.fresher_reason}
                      </div>
                    </td>
                    <td data-value={job.match_score}>
                      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: '0.2rem' }}>
                        <MatchGauge score={job.match_score} />
                        {job.direct_ats_provider && (
                          <div className="hint">Direct Link</div>
                        )}
                      </div>
                    </td>
                    <td>
                      <span
                        className={`badge ${
                          job.application_status === 'applied'
                            ? 'ok'
                            : job.application_status === 'staged'
                              ? 'info'
                              : job.application_status === 'needs_human_action' || job.application_status === 'failed'
                                ? 'warn'
                                : ''
                        }`}
                      >
                        {humanAppStatus(job.application_status)}
                      </span>
                    </td>
                    <td>
                      <div className="row-actions">
                        <button type="button" onClick={() => onInspect(job)}>
                          Details
                        </button>
                        <button
                          type="button"
                          className="primary"
                          disabled={busyJobId === job.id || job.application_status === 'applied'}
                          onClick={() => onQuickStage(job)}
                        >
                          {busyJobId === job.id
                            ? 'Applying…'
                            : job.application_status === 'applied'
                              ? 'Applied'
                              : 'Apply'}
                        </button>
                        <a
                          href={targetUrl}
                          target="_blank"
                          rel="noreferrer"
                          className="btn-link"
                          aria-label={`Open ${job.title} at ${job.company} in new tab`}
                        >
                          <ExternalLink size={14} aria-hidden="true" />
                        </a>
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}
