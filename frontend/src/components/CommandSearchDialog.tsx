import { useEffect, useRef, useState } from 'react';
import { ArrowUpRight, Search, Sparkles, X } from 'lucide-react';
import { api } from '../api';
import type { DashboardTab, JobRecord } from '../types';

interface CommandSearchDialogProps {
  open: boolean;
  onClose: () => void;
  onSelectJob: (job: JobRecord) => void;
  onSwitchTab: (tab: DashboardTab) => void;
}

export function CommandSearchDialog({
  open,
  onClose,
  onSelectJob,
  onSwitchTab,
}: CommandSearchDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<JobRecord[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open) {
      if (!dlg.open) dlg.showModal();
      setTimeout(() => inputRef.current?.focus(), 20);
    } else if (dlg.open) {
      dlg.close();
    }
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

  useEffect(() => {
    if (!open) return;
    let active = true;
    const timer = window.setTimeout(() => {
      setLoading(true);
      void api
        .listJobs({
          tab: query.trim() ? 'all' : 'undisclosed',
          search: query.trim(),
          limit: 20,
        })
        .then((res) => {
          if (!active) return;
          const ranked = [...res.items].sort(
            (a, b) =>
              Number(b.qualified_strict) - Number(a.qualified_strict) ||
              Number(b.fresher_eligible) - Number(a.fresher_eligible) ||
              b.match_score - a.match_score,
          );
          setResults(ranked.slice(0, 12));
        })
        .catch(() => {
          if (active) setResults([]);
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }, 160);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [open, query]);

  return (
    <dialog ref={dialogRef} className="cmd-dialog" aria-labelledby="cmd-search-title">
      <div className="cmd-header">
        <Search size={17} aria-hidden="true" className="cmd-search-icon" />
        <label htmlFor="cmd-search-input" id="cmd-search-title" className="visually-hidden">
          Quick Find Jobs Across Feeds
        </label>
        <input
          id="cmd-search-input"
          ref={inputRef}
          type="text"
          className="cmd-input"
          placeholder="Search company, role, skill, or city (e.g. Rubrik, Numrah, Python, Bengaluru)…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <button type="button" className="cmd-close-btn" onClick={onClose} aria-label="Close quick find">
          <X size={16} aria-hidden="true" />
        </button>
      </div>

      <div className="cmd-quick-links" aria-label="Quick views">
        <button
          type="button"
          onClick={() => {
            onSwitchTab('qualified');
            onClose();
          }}
        >
          Ready to Apply
        </button>
        <button
          type="button"
          onClick={() => {
            onSwitchTab('incoming');
            onClose();
          }}
        >
          New Jobs
        </button>
        <button
          type="button"
          onClick={() => {
            onSwitchTab('undisclosed');
            onClose();
          }}
        >
          Matched Roles
        </button>
        <button
          type="button"
          onClick={() => {
            onSwitchTab('applications');
            onClose();
          }}
        >
          Applied
        </button>
      </div>

      <div className="cmd-results">
        {loading && <div className="cmd-empty">Searching connected job boards…</div>}
        {!loading && results.length === 0 && (
          <div className="cmd-empty">No matching jobs found for &ldquo;{query}&rdquo;.</div>
        )}
        {!loading &&
          results.map((job) => (
            <button
              key={job.id}
              type="button"
              className="cmd-result-row"
              onClick={() => {
                onSelectJob(job);
                onClose();
              }}
            >
              <div className="cmd-result-main">
                <div className="cmd-result-title">
                  <strong>{job.company}</strong>
                  <span>&middot; {job.title}</span>
                </div>
                <div className="cmd-result-sub">
                  {job.location} &middot;{' '}
                  {job.salary_min_lpa !== null
                    ? `${job.salary_min_lpa}${job.salary_max_lpa ? `–${job.salary_max_lpa}` : ''} LPA`
                    : job.salary_raw || 'Salary not listed'}
                </div>
              </div>
              <div className="cmd-result-right">
                <span className="badge info">
                  <Sparkles size={11} aria-hidden="true" /> {Math.round(job.match_score)}%
                </span>
                <ArrowUpRight size={15} aria-hidden="true" />
              </div>
            </button>
          ))}
      </div>
    </dialog>
  );
}
