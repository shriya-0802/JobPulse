import { useEffect, useState } from 'react';
import { ExternalLink, Plus, RefreshCw, Trash2 } from 'lucide-react';
import { api } from '../api';
import type { FilterPolicy, JobSource, SourceType } from '../types';

interface SourcesAndPolicyViewProps {
  sources: JobSource[];
  policy: FilterPolicy;
  onRefresh: () => void;
  onNotify: (msg: string, tone: 'ok' | 'err' | 'info') => void;
}

export function SourcesAndPolicyView({
  sources,
  policy,
  onRefresh,
  onNotify,
}: SourcesAndPolicyViewProps) {
  const [draftPolicy, setDraftPolicy] = useState<FilterPolicy>(policy);

  useEffect(() => {
    setDraftPolicy(policy);
  }, [policy]);
  const [name, setName] = useState('');
  const [sourceType, setSourceType] = useState<SourceType>('google_sheet');
  const [urlOrSlug, setUrlOrSlug] = useState('');
  const [notes, setNotes] = useState('');
  const [busy, setBusy] = useState(false);

  async function savePolicy(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.updatePolicy(draftPolicy);
      onNotify('Saved preferences & refreshed job matches.', 'ok');
      onRefresh();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Failed to save policy', 'err');
    } finally {
      setBusy(false);
    }
  }

  async function addSource(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.createSource({
        name: name.trim(),
        source_type: sourceType,
        url_or_slug: urlOrSlug.trim(),
        enabled: true,
        notes: notes.trim(),
      });
      setName('');
      setUrlOrSlug('');
      setNotes('');
      onNotify('Added new job source. Click Sync to fetch its roles.', 'ok');
      onRefresh();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Failed to add source', 'err');
    } finally {
      setBusy(false);
    }
  }

  async function toggleSource(src: JobSource) {
    try {
      await api.updateSource(src.id, { enabled: !src.enabled });
      onRefresh();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Failed to toggle source', 'err');
    }
  }

  async function syncOne(src: JobSource) {
    setBusy(true);
    try {
      const res = await api.syncSource(src.id);
      onNotify(`Synced ${src.name}: ${res.total_processed} processed, ${res.new_discovered} new.`, 'ok');
      onRefresh();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Source sync failed', 'err');
    } finally {
      setBusy(false);
    }
  }

  async function removeSource(src: JobSource) {
    try {
      await api.deleteSource(src.id);
      onNotify(`Removed source ${src.name}`, 'info');
      onRefresh();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Failed to delete source', 'err');
    }
  }

  return (
    <div className="grid-2">
      <form className="panel-card" onSubmit={savePolicy}>
        <h2 style={{ marginTop: 0 }}>Matching &amp; Auto-Apply Preferences</h2>

        <fieldset className="form-group-box">
          <legend>Compensation &amp; Eligibility</legend>
          <div className="field" style={{ marginBlockEnd: '0.75rem' }}>
            <label htmlFor="min-lpa">Minimum Annual Salary Preference (LPA)</label>
            <input
              id="min-lpa"
              type="number"
              step="0.5"
              min="0"
              value={draftPolicy.min_package_lpa}
              onChange={(e) => setDraftPolicy({ ...draftPolicy, min_package_lpa: Number(e.target.value) })}
              required
            />
          </div>

          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={draftPolicy.strict_greater_than}
              onChange={(e) => setDraftPolicy({ ...draftPolicy, strict_greater_than: e.target.checked })}
            />
            <span>Require salary strictly above my minimum preference</span>
          </label>

          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={draftPolicy.require_fresher_0_yoe}
              onChange={(e) => setDraftPolicy({ ...draftPolicy, require_fresher_0_yoe: e.target.checked })}
            />
            <span>Fresher roles only (your internships count as experience)</span>
          </label>

          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={draftPolicy.allow_internships}
              onChange={(e) => setDraftPolicy({ ...draftPolicy, allow_internships: e.target.checked })}
            />
            <span>Include high-match internships and winter/summer programs</span>
          </label>

          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={draftPolicy.require_india_or_remote}
              onChange={(e) => setDraftPolicy({ ...draftPolicy, require_india_or_remote: e.target.checked })}
            />
            <span>India (Bengaluru / PAN India) or Worldwide Remote roles only</span>
          </label>

          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={draftPolicy.allow_undisclosed_ctc_auto_apply}
              onChange={(e) =>
                setDraftPolicy({ ...draftPolicy, allow_undisclosed_ctc_auto_apply: e.target.checked })
              }
            />
            <span>Include roles with unlisted salary in automatic applying (off by default)</span>
          </label>
        </fieldset>

        <fieldset className="form-group-box">
          <legend>Background Refresh &amp; Auto-Apply</legend>
          <div className="field" style={{ marginBlockEnd: '0.75rem' }}>
            <label htmlFor="min-score">Minimum Skill Match Score (0–100)</label>
            <input
              id="min-score"
              type="number"
              min="0"
              max="100"
              value={draftPolicy.min_match_score}
              onChange={(e) => setDraftPolicy({ ...draftPolicy, min_match_score: Number(e.target.value) })}
            />
          </div>

          <div className="field" style={{ marginBlockEnd: '0.75rem' }}>
            <label htmlFor="apply-mode">How Applications Are Handled</label>
            <select
              id="apply-mode"
              value={draftPolicy.auto_apply_mode}
              onChange={(e) =>
                setDraftPolicy({
                  ...draftPolicy,
                  auto_apply_mode: e.target.value as 'stage_review' | 'live_submit',
                })
              }
            >
              <option value="stage_review">Prepare &amp; preview form before sending (recommended)</option>
              <option value="live_submit">Send automatically when all details fit and no CAPTCHA is shown</option>
            </select>
          </div>

          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={draftPolicy.auto_apply_enabled}
              onChange={(e) => setDraftPolicy({ ...draftPolicy, auto_apply_enabled: e.target.checked })}
            />
            <span>Automatically prepare applications for new matching roles</span>
          </label>

          <div style={{ display: 'flex', gap: '0.75rem', marginTop: '0.6rem', flexWrap: 'wrap' }}>
            <div className="field" style={{ flex: '1 1 130px' }}>
              <label htmlFor="max-cycle">Max Apps Per Run</label>
              <input
                id="max-cycle"
                type="number"
                min="1"
                max="50"
                value={draftPolicy.max_applications_per_cycle}
                onChange={(e) =>
                  setDraftPolicy({ ...draftPolicy, max_applications_per_cycle: Number(e.target.value) })
                }
              />
            </div>
            <div className="field" style={{ flex: '1 1 150px' }}>
              <label htmlFor="poll-sec">Check Interval (seconds)</label>
              <input
                id="poll-sec"
                type="number"
                min="30"
                max="86400"
                value={draftPolicy.poll_interval_seconds}
                onChange={(e) => setDraftPolicy({ ...draftPolicy, poll_interval_seconds: Number(e.target.value) })}
              />
            </div>
          </div>
        </fieldset>

        <button type="submit" className="primary" disabled={busy}>
          Save Preferences &amp; Refresh Matches
        </button>
      </form>

      <div className="panel-card">
        <h2 style={{ marginTop: 0 }}>Connected Job Feeds</h2>
        <form onSubmit={addSource} style={{ marginBlockEnd: '1rem' }}>
          <fieldset className="form-group-box">
            <legend>Add Sheet or Company Board</legend>
            <div className="field" style={{ marginBlockEnd: '0.5rem' }}>
              <label htmlFor="src-name">Source Name</label>
              <input
                id="src-name"
                type="text"
                placeholder="e.g., Razorpay Careers or Freshers Sheet"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </div>
            <div className="field" style={{ marginBlockEnd: '0.5rem' }}>
              <label htmlFor="src-type">Connector Type</label>
              <select
                id="src-type"
                value={sourceType}
                onChange={(e) => setSourceType(e.target.value as SourceType)}
              >
                <option value="google_sheet">Google Sheet URL (preserves Apply hyperlinks)</option>
                <option value="jobfound">Jobfound Portal Search</option>
                <option value="instahyre">Instahyre Portal Search</option>
                <option value="unstop">Unstop Portal Search</option>
                <option value="internshala">Internshala Fresher Board</option>
                <option value="greenhouse">Greenhouse Board Slug / URL</option>
                <option value="lever">Lever Board Slug / URL</option>
                <option value="ashby">Ashby Board Slug / URL</option>
                <option value="remotive">Remotive API URL</option>
                <option value="himalayas">Himalayas API URL</option>
                <option value="arbeitnow">Arbeitnow API URL</option>
                <option value="json_feed">Custom JSON Jobs Feed</option>
                <option value="rss_feed">RSS / Atom Jobs Feed</option>
              </select>
            </div>
            <div className="field" style={{ marginBlockEnd: '0.5rem' }}>
              <label htmlFor="src-url">Google Sheet URL, Feed URL, or Company Slug</label>
              <input
                id="src-url"
                type="text"
                placeholder="https://docs.google.com/spreadsheets/d/... or stripe"
                value={urlOrSlug}
                onChange={(e) => setUrlOrSlug(e.target.value)}
                required
              />
            </div>
            <div className="field" style={{ marginBlockEnd: '0.65rem' }}>
              <label htmlFor="src-notes">Notes (Optional)</label>
              <input
                id="src-notes"
                type="text"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
            </div>
            <button type="submit" className="primary" disabled={busy}>
              <Plus size={15} aria-hidden="true" />
              Add Job Source
            </button>
          </fieldset>
        </form>

        <div style={{ marginBottom: '0.9rem', padding: '0.75rem 0.9rem', borderRadius: '10px', background: 'var(--surface-subtle)', border: '1px solid var(--border)' }}>
          <div style={{ fontWeight: 700, fontSize: '0.84rem', marginBottom: '0.25rem' }}>
            Signed-In Portals (LinkedIn, Naukri, Foundit)
          </div>
          <p className="hint" style={{ margin: '0 0 0.55rem' }}>
            Jobfound, Instahyre, Unstop, and Internshala sync live without signing in (and Jobfound includes direct LinkedIn links). For portals that require a signed-in browser session or CAPTCHA, jump straight to pre-filtered fresher searches below and add any opening via <strong>+ Add Job</strong>:
          </p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.45rem' }}>
            <a
              href="https://www.linkedin.com/jobs/search/?keywords=Software%20Engineer&location=Bengaluru%2C%20Karnataka%2C%20India&f_E=1%2C2"
              target="_blank"
              rel="noreferrer"
              className="btn-link"
            >
              LinkedIn Search <ExternalLink size={13} aria-hidden="true" />
            </a>
            <a
              href="https://www.naukri.com/fresher-software-engineer-jobs-in-bengaluru?experience=0"
              target="_blank"
              rel="noreferrer"
              className="btn-link"
            >
              Naukri Search <ExternalLink size={13} aria-hidden="true" />
            </a>
            <a
              href="https://www.foundit.in/srp/results?query=software%20engineer&locations=Bengaluru&experienceRanges=0~1"
              target="_blank"
              rel="noreferrer"
              className="btn-link"
            >
              Foundit Search <ExternalLink size={13} aria-hidden="true" />
            </a>
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.55rem' }}>
          {sources.map((src) => (
            <div
              key={src.id}
              style={{
                border: '1px solid var(--border)',
                borderRadius: '8px',
                padding: '0.65rem 0.8rem',
                display: 'flex',
                flexWrap: 'wrap',
                justifyContent: 'space-between',
                gap: '0.5rem',
                alignItems: 'center',
              }}
            >
              <div style={{ minWidth: 0, flex: '1 1 240px' }}>
                <div style={{ fontWeight: 700 }}>
                  {src.name} <span className="badge">{src.source_type}</span>
                </div>
                <div className="hint" style={{ overflowWrap: 'anywhere' }}>
                  {src.url_or_slug}
                </div>
                <div className="hint">
                  Status: {src.last_status} · {src.last_total_count} roles ({src.last_new_count} new)
                  {src.last_error ? ` · Error: ${src.last_error}` : ''}
                </div>
              </div>
              <div style={{ display: 'flex', gap: '0.4rem', alignItems: 'center' }}>
                <button type="button" onClick={() => void toggleSource(src)}>
                  {src.enabled ? 'Enabled' : 'Paused'}
                </button>
                <button type="button" onClick={() => void syncOne(src)} disabled={busy}>
                  <RefreshCw size={14} aria-hidden="true" />
                  Sync
                </button>
                <button
                  type="button"
                  className="danger"
                  onClick={() => void removeSource(src)}
                  aria-label={`Delete source ${src.name}`}
                >
                  <Trash2 size={14} aria-hidden="true" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
