import { useEffect, useRef, useState } from 'react';
import { X } from 'lucide-react';
import { api } from '../api';

interface IngestJobDialogProps {
  open: boolean;
  onClose: () => void;
  onIngested: () => void;
  onNotify: (msg: string, tone: 'ok' | 'err' | 'info') => void;
}

export function IngestJobDialog({ open, onClose, onIngested, onNotify }: IngestJobDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [company, setCompany] = useState('');
  const [title, setTitle] = useState('');
  const [location, setLocation] = useState('Bengaluru, India');
  const [salaryText, setSalaryText] = useState('');
  const [experienceLabel, setExperienceLabel] = useState('Entry level');
  const [applyUrl, setApplyUrl] = useState('');
  const [description, setDescription] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open && !dlg.open) dlg.showModal();
    if (!open && dlg.open) dlg.close();
  }, [open]);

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

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await api.ingestJob({
        company,
        title,
        location,
        domain: 'Software engineering',
        experience_label: experienceLabel,
        salary_text: salaryText,
        description,
        apply_url: applyUrl,
        source_name: 'Added Manually',
      });
      const qualMsg = res.qualified_new_ids.length > 0 ? 'Matched and ready to apply!' : 'Added to your job list for review.';
      onNotify(`Added ${company} — ${title}. ${qualMsg}`, 'ok');
      setCompany('');
      setTitle('');
      setSalaryText('');
      setApplyUrl('');
      setDescription('');
      onIngested();
      dialogRef.current?.close();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Could not add job', 'err');
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog ref={dialogRef} aria-labelledby="ingest-title">
      <div className="dialog-head">
        <div>
          <h1 id="ingest-title">Add a Job Opportunity</h1>
          <p className="hint" style={{ margin: '0.2rem 0 0' }}>
            Paste any job link you found online to check your profile fit and prepare your application.
          </p>
        </div>
        <button type="button" onClick={() => dialogRef.current?.close()} autoFocus>
          <X size={16} aria-hidden="true" />
          Close
        </button>
      </div>

      <form onSubmit={handleSubmit}>
        <div className="grid-2">
          <div className="field">
            <label htmlFor="ing-company">Company</label>
            <input
              id="ing-company"
              type="text"
              value={company}
              onChange={(e) => setCompany(e.target.value)}
              required
            />
          </div>
          <div className="field">
            <label htmlFor="ing-title">Role Title</label>
            <input
              id="ing-title"
              type="text"
              placeholder="e.g., Software Engineer - 1 (Backend)"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              required
            />
          </div>
          <div className="field">
            <label htmlFor="ing-location">Location</label>
            <input
              id="ing-location"
              type="text"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              required
            />
          </div>
          <div className="field">
            <label htmlFor="ing-salary">Salary / Stipend (Optional)</label>
            <input
              id="ing-salary"
              type="text"
              placeholder="e.g., 12 LPA or ₹85,000/month"
              value={salaryText}
              onChange={(e) => setSalaryText(e.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="ing-exp">Experience Level</label>
            <select
              id="ing-exp"
              value={experienceLabel}
              onChange={(e) => setExperienceLabel(e.target.value)}
            >
              <option value="Entry level">Entry level / New Grad</option>
              <option value="Internship">Internship</option>
              <option value="Not specified">Not specified</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="ing-url">Application Link</label>
            <input
              id="ing-url"
              type="url"
              placeholder="https://company.com/careers/..."
              value={applyUrl}
              onChange={(e) => setApplyUrl(e.target.value)}
              required
            />
          </div>
        </div>
        <div className="field" style={{ marginTop: '0.75rem' }}>
          <label htmlFor="ing-desc">Job Description or Key Skills</label>
          <textarea
            id="ing-desc"
            rows={4}
            placeholder="Paste details (e.g., Python, Java Spring Boot, React, AWS, LLM/RAG)..."
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </div>
        <div style={{ marginTop: '0.9rem', display: 'flex', justifyContent: 'flex-end', gap: '0.5rem' }}>
          <button type="button" onClick={() => dialogRef.current?.close()}>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={busy}>
            {busy ? 'Checking Fit…' : 'Add & Check Fit'}
          </button>
        </div>
      </form>
    </dialog>
  );
}
