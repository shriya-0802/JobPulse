import { useEffect, useRef, useState } from 'react';
import { ExternalLink, Play, ShieldCheck, X } from 'lucide-react';
import { api } from '../api';
import type { ApplicationAttempt, JobRecord } from '../types';

interface JobDetailDialogProps {
  job: JobRecord | null;
  onClose: () => void;
  onUpdated: (updatedJob?: JobRecord) => void;
  onNotify: (msg: string, tone: 'ok' | 'err' | 'info') => void;
}

export function JobDetailDialog({ job, onClose, onUpdated, onNotify }: JobDetailDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [coverLetter, setCoverLetter] = useState('');
  const [minLpaInput, setMinLpaInput] = useState('');
  const [maxLpaInput, setMaxLpaInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [attemptResult, setAttemptResult] = useState<ApplicationAttempt | null>(null);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (job) {
      setAttemptResult(null);
      setMinLpaInput(job.salary_min_lpa !== null ? String(job.salary_min_lpa) : '');
      setMaxLpaInput(job.salary_max_lpa !== null ? String(job.salary_max_lpa) : '');
      if (!dlg.open) dlg.showModal();
      void api
        .getJobDetail(job.id)
        .then((res) => setCoverLetter(res.suggested_cover_letter))
        .catch(() => setCoverLetter(''));
    } else if (dlg.open) {
      dlg.close();
    }
  }, [job]);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    const handleClose = () => {
      dlg.returnValue = '';
      onClose();
    };
    let pressedOutside = false;
    const isOutside = (e: PointerEvent) => {
      const r = dlg.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    const onDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e)) dlg.close();
      pressedOutside = false;
    };
    dlg.addEventListener('close', handleClose);
    dlg.addEventListener('pointerdown', onDown);
    dlg.addEventListener('pointerup', onUp);
    return () => {
      dlg.removeEventListener('close', handleClose);
      dlg.removeEventListener('pointerdown', onDown);
      dlg.removeEventListener('pointerup', onUp);
    };
  }, [onClose]);

  async function handleApply(mode: 'stage_review' | 'live_submit') {
    if (!job) return;
    setBusy(true);
    try {
      const res = await api.applyToJob(job.id, mode, coverLetter);
      setAttemptResult(res);
      onNotify(
        `${job.company} (${job.title}): ${res.status}${res.error_message ? ` — ${res.error_message}` : ''}`,
        res.status === 'applied' || res.status === 'staged' ? 'ok' : 'info',
      );
      onUpdated();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Application error', 'err');
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveCtc(e: React.FormEvent) {
    e.preventDefault();
    if (!job) return;
    const minV = Number(minLpaInput);
    const maxV = maxLpaInput.trim() ? Number(maxLpaInput) : minV;
    if (Number.isNaN(minV) || minV < 0 || Number.isNaN(maxV) || maxV < minV) {
      onNotify('Enter valid CTC values in LPA (Max >= Min >= 0)', 'err');
      return;
    }
    setBusy(true);
    try {
      const updated = await api.setJobCtc(job.id, minV, maxV);
      onNotify(`Updated verified CTC for ${job.company} (${minV}–${maxV} LPA)`, 'ok');
      onUpdated(updated);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Failed to update CTC', 'err');
    } finally {
      setBusy(false);
    }
  }

  async function handleSkip() {
    if (!job) return;
    setBusy(true);
    try {
      await api.skipJob(job.id);
      onNotify(`Skipped ${job.company} — ${job.title}`, 'info');
      onUpdated();
      dialogRef.current?.close();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Failed to skip job', 'err');
    } finally {
      setBusy(false);
    }
  }

  const targetUrl = job ? job.direct_ats_url ?? job.apply_url : '#';

  return (
    <dialog ref={dialogRef} aria-labelledby="job-dialog-title">
      {job && (
        <>
          <div className="dialog-head">
            <div>
              <h1 id="job-dialog-title">
                {job.title} — {job.company}
              </h1>
              <p className="hint" style={{ margin: '0.25rem 0 0' }}>
                {job.location} · {job.domain || 'Software'} · Match {job.match_score}% · Source: {job.source_name}
              </p>
            </div>
            <button
              type="button"
              onClick={() => dialogRef.current?.close()}
              aria-label="Close job inspection dialog"
              autoFocus
            >
              <X size={16} aria-hidden="true" />
              Close
            </button>
          </div>

          <div className="grid-2" style={{ marginBlockEnd: '1rem' }}>
            <div className="panel-card">
              <h2 style={{ marginTop: 0, fontSize: '1rem' }}>Eligibility &amp; Match Summary</h2>
              <ul style={{ margin: 0, paddingInlineStart: '1.1rem', fontSize: '0.88rem' }}>
                <li>
                  <strong>Experience Level:</strong> {job.fresher_eligible ? 'Fresher Friendly' : 'Not Eligible'} — {job.fresher_reason}
                </li>
                <li>
                  <strong>Salary Details:</strong> {job.package_status === 'verified_gt_min' ? 'Meets compensation target' : job.package_status === 'below_or_equal_min' ? 'Below compensation target' : 'Not listed'} — {job.package_note}
                </li>
                <li>
                  <strong>Location:</strong> {job.location_eligible ? 'Matches' : 'Outside Area'} — {job.location_reason}
                </li>
                <li>
                  <strong>Field:</strong> {job.domain_eligible ? 'Tech / Software' : 'Other Field'} — {job.domain_reason}
                </li>
              </ul>
              {job.matched_skills.length > 0 && (
                <div style={{ marginTop: '0.65rem' }}>
                  <strong style={{ fontSize: '0.85rem' }}>Matching Skills:</strong>
                  <div className="skill-tags">
                    {job.matched_skills.map((s) => (
                      <span key={s} className="skill-tag">
                        {s}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <form className="panel-card" onSubmit={handleSaveCtc}>
              <h2 style={{ marginTop: 0, fontSize: '1rem' }}>Update Listed Salary (LPA)</h2>
              <p className="hint" style={{ marginTop: 0 }}>
                If salary wasn&apos;t shown in the post, add the package you verified on the company page to move this job into Ready to Apply.
              </p>
              <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                <div className="field" style={{ flex: '1 1 110px' }}>
                  <label htmlFor="ctc-min">Min Salary (LPA)</label>
                  <input
                    id="ctc-min"
                    type="number"
                    step="0.1"
                    min="0"
                    value={minLpaInput}
                    onChange={(e) => setMinLpaInput(e.target.value)}
                    required
                  />
                </div>
                <div className="field" style={{ flex: '1 1 110px' }}>
                  <label htmlFor="ctc-max">Max Salary (LPA)</label>
                  <input
                    id="ctc-max"
                    type="number"
                    step="0.1"
                    min="0"
                    value={maxLpaInput}
                    onChange={(e) => setMaxLpaInput(e.target.value)}
                  />
                </div>
              </div>
              <div style={{ marginTop: '0.75rem', display: 'flex', gap: '0.5rem' }}>
                <button type="submit" disabled={busy}>
                  Save Salary
                </button>
                <a href={targetUrl} target="_blank" rel="noreferrer" className="btn-link">
                  Open Application Page
                  <ExternalLink size={14} aria-hidden="true" />
                </a>
              </div>
            </form>
          </div>

          <div className="field" style={{ marginBlockEnd: '1rem' }}>
            <label htmlFor="tailored-cover">Personalized Cover Letter</label>
            <textarea
              id="tailored-cover"
              rows={6}
              value={coverLetter}
              onChange={(e) => setCoverLetter(e.target.value)}
            />
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.6rem', marginBlockEnd: '1rem' }}>
            <button type="button" className="primary" disabled={busy || job.application_status === 'applied'} onClick={() => void handleApply('live_submit')}>
              <Play size={16} aria-hidden="true" />
              {busy ? 'Applying…' : job.application_status === 'applied' ? 'Applied' : 'Apply Now'}
            </button>
            <button type="button" disabled={busy} onClick={() => void handleApply('stage_review')}>
              <ShieldCheck size={16} aria-hidden="true" />
              Prepare Only
            </button>
            <button type="button" className="danger" disabled={busy} onClick={() => void handleSkip()}>
              Skip Job
            </button>
          </div>

          {attemptResult && (
            <div className="panel-card" style={{ marginTop: '0.75rem' }}>
              <h2 style={{ marginTop: 0, fontSize: '1rem' }}>
                Application Status — {attemptResult.status.replace(/_/g, ' ')}
              </h2>
              {attemptResult.error_message && (
                <p style={{ color: 'var(--warn-fg)', marginTop: 0 }}>{attemptResult.error_message}</p>
              )}
              <p className="hint">
                Auto-filled fields: {Object.keys(attemptResult.filled_fields).join(', ') || 'None'}
                {attemptResult.missing_required_fields.length > 0 &&
                  ` · Needs input: ${attemptResult.missing_required_fields.join(', ')}`}
              </p>
              {attemptResult.screenshot_url && (
                <img
                  src={attemptResult.screenshot_url}
                  alt={`Application preview for ${attemptResult.company}`}
                  className="screenshot-img"
                />
              )}
            </div>
          )}
        </>
      )}
    </dialog>
  );
}
