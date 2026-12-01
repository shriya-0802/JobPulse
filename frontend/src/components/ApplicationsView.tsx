import { ExternalLink } from 'lucide-react';
import type { ActivityEntry, ApplicationAttempt } from '../types';

interface ApplicationsViewProps {
  attempts: ApplicationAttempt[];
  activity: ActivityEntry[];
}

export function ApplicationsView({ attempts, activity }: ApplicationsViewProps) {
  return (
    <div className="grid-2">
      <div className="panel-card">
        <h2 style={{ marginTop: 0 }}>Your Application History ({attempts.length})</h2>
        {attempts.length === 0 ? (
          <p className="hint">
            No applications prepared yet. Open any job and click <strong>Prepare Form</strong> to fill out your details automatically.
          </p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
            {attempts.map((a) => (
              <article
                key={a.id}
                style={{
                  border: '1px solid var(--border)',
                  borderRadius: '10px',
                  padding: '0.85rem',
                }}
              >
                <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: '0.5rem' }}>
                  <div>
                    <strong>{a.company}</strong> — {a.title}
                  </div>
                  <span
                    className={`badge ${
                      a.status === 'applied'
                        ? 'ok'
                        : a.status === 'staged'
                          ? 'info'
                          : a.status === 'needs_human_action'
                            ? 'warn'
                            : 'err'
                    }`}
                  >
                    {a.status === 'applied'
                      ? 'Submitted (Check Inbox for Company Mail)'
                      : a.status === 'staged'
                        ? 'Form Prepared'
                        : a.status === 'needs_human_action'
                          ? 'Needs Verification / CAPTCHA'
                          : a.status}
                  </span>
                </div>
                <p className="hint" style={{ margin: '0.35rem 0' }}>
                  Auto-filled: {Object.keys(a.filled_fields).join(', ') || 'None'}
                  {a.missing_required_fields.length > 0 && ` · Needs review: ${a.missing_required_fields.join(', ')}`}
                </p>
                {a.error_message && (
                  <p style={{ color: 'var(--warn-fg)', fontSize: '0.84rem', margin: '0.25rem 0' }}>
                    {a.error_message}
                  </p>
                )}
                <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginTop: '0.45rem' }}>
                  <a href={a.target_url} target="_blank" rel="noreferrer" className="btn-link">
                    Open Application Page <ExternalLink size={14} aria-hidden="true" />
                  </a>
                </div>
                {a.screenshot_url && (
                  <img
                    src={a.screenshot_url}
                    alt={`Application preview for ${a.company} ${a.title}`}
                    className="screenshot-img"
                    style={{ marginTop: '0.6rem' }}
                  />
                )}
              </article>
            ))}
          </div>
        )}
      </div>

      <div className="panel-card">
        <h2 style={{ marginTop: 0 }}>Recent Updates</h2>
        <ul className="activity-list">
          {activity.map((entry) => (
            <li key={entry.id} className="activity-item">
              <span className={`badge ${entry.level === 'error' ? 'err' : entry.level === 'warning' ? 'warn' : 'info'}`}>
                {entry.category.replace(/_/g, ' ')}
              </span>
              <span style={{ flex: '1 1 220px' }}>{entry.message}</span>
              <time className="hint" dateTime={entry.created_at}>
                {new Date(entry.created_at).toLocaleTimeString()}
              </time>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
