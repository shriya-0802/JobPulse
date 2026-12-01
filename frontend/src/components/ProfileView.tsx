import { useEffect, useState } from 'react';
import { Upload } from 'lucide-react';
import { api } from '../api';
import type { CandidateProfile } from '../types';

interface ProfileViewProps {
  profile: CandidateProfile;
  onUpdated: () => void;
  onNotify: (msg: string, tone: 'ok' | 'err' | 'info') => void;
}

export function ProfileView({ profile, onUpdated, onNotify }: ProfileViewProps) {
  const [draft, setDraft] = useState<CandidateProfile>(profile);
  const [skillsText, setSkillsText] = useState(profile.skills.join(', '));

  useEffect(() => {
    setDraft(profile);
    setSkillsText(profile.skills.join(', '));
  }, [profile]);
  const [busy, setBusy] = useState(false);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const parsedSkills = skillsText
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      await api.updateProfile({ ...draft, skills: parsedSkills });
      onNotify('Saved Shriya profile and re-scored all jobs.', 'ok');
      onUpdated();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Failed to save profile', 'err');
    } finally {
      setBusy(false);
    }
  }

  async function handleResumeUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    try {
      const res = await api.uploadResume(file);
      onNotify(`Uploaded and parsed resume (${res.resume_path.split('/').pop()})`, 'ok');
      onUpdated();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Resume upload failed', 'err');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="panel-card">
      <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: '1rem', marginBlockEnd: '1rem' }}>
        <div>
          <h2 style={{ margin: 0 }}>Resume &amp; Application Details</h2>
          <p className="hint" style={{ margin: '0.2rem 0 0' }}>
            Resume PDF ready for automatic form uploads ({draft.resume_path ? 'Shriya_Mohanty_Resume.pdf' : 'Default PDF'})
          </p>
        </div>
        <label className="btn-link" style={{ cursor: 'pointer' }}>
          <Upload size={15} aria-hidden="true" />
          Upload / Replace Resume PDF
          <input
            type="file"
            accept="application/pdf,.pdf"
            onChange={(e) => void handleResumeUpload(e)}
            style={{ display: 'none' }}
          />
        </label>
      </div>

      <form onSubmit={handleSave}>
        <div className="grid-2">
          <fieldset className="form-group-box">
            <legend>Identity &amp; Links</legend>
            <div className="field" style={{ marginBlockEnd: '0.6rem' }}>
              <label htmlFor="prof-name">Full Name</label>
              <input
                id="prof-name"
                type="text"
                autoComplete="name"
                value={draft.full_name}
                onChange={(e) => setDraft({ ...draft, full_name: e.target.value })}
                required
              />
            </div>
            <div className="field" style={{ marginBlockEnd: '0.6rem' }}>
              <label htmlFor="prof-email">Email</label>
              <input
                id="prof-email"
                type="email"
                autoComplete="email"
                value={draft.email}
                onChange={(e) => setDraft({ ...draft, email: e.target.value })}
                required
              />
            </div>
            <div className="field" style={{ marginBlockEnd: '0.6rem' }}>
              <label htmlFor="prof-phone">Phone</label>
              <input
                id="prof-phone"
                type="tel"
                autoComplete="tel"
                value={draft.phone}
                onChange={(e) => setDraft({ ...draft, phone: e.target.value })}
                required
              />
            </div>
            <div className="field" style={{ marginBlockEnd: '0.6rem' }}>
              <label htmlFor="prof-loc">Current Location</label>
              <input
                id="prof-loc"
                type="text"
                value={draft.location}
                onChange={(e) => setDraft({ ...draft, location: e.target.value })}
                required
              />
            </div>
            <div className="field" style={{ marginBlockEnd: '0.6rem' }}>
              <label htmlFor="prof-li">LinkedIn URL</label>
              <input
                id="prof-li"
                type="url"
                value={draft.linkedin_url}
                onChange={(e) => setDraft({ ...draft, linkedin_url: e.target.value })}
              />
            </div>
            <div className="field" style={{ marginBlockEnd: '0.6rem' }}>
              <label htmlFor="prof-gh">GitHub URL</label>
              <input
                id="prof-gh"
                type="url"
                placeholder="https://github.com/your-username"
                value={draft.github_url}
                onChange={(e) => setDraft({ ...draft, github_url: e.target.value })}
              />
            </div>
            <div className="field">
              <label htmlFor="prof-lc">LeetCode URL</label>
              <input
                id="prof-lc"
                type="url"
                placeholder="https://leetcode.com/u/your-handle"
                value={draft.leetcode_url}
                onChange={(e) => setDraft({ ...draft, leetcode_url: e.target.value })}
              />
            </div>
          </fieldset>

          <fieldset className="form-group-box">
            <legend>Education &amp; Application Answers</legend>
            <div className="field" style={{ marginBlockEnd: '0.6rem' }}>
              <label htmlFor="prof-college">College / University</label>
              <input
                id="prof-college"
                type="text"
                value={draft.college}
                onChange={(e) => setDraft({ ...draft, college: e.target.value })}
              />
            </div>
            <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginBlockEnd: '0.6rem' }}>
              <div className="field" style={{ flex: '1 1 110px' }}>
                <label htmlFor="prof-grad">Grad Year</label>
                <input
                  id="prof-grad"
                  type="number"
                  value={draft.graduation_year}
                  onChange={(e) => setDraft({ ...draft, graduation_year: Number(e.target.value) })}
                />
              </div>
              <div className="field" style={{ flex: '1 1 110px' }}>
                <label htmlFor="prof-cgpa">CGPA</label>
                <input
                  id="prof-cgpa"
                  type="text"
                  value={draft.cgpa}
                  onChange={(e) => setDraft({ ...draft, cgpa: e.target.value })}
                />
              </div>
              <div className="field" style={{ flex: '1 1 110px' }}>
                <label htmlFor="prof-yoe">Work Experience (Years)</label>
                <input
                  id="prof-yoe"
                  type="number"
                  step="0.5"
                  min="0"
                  value={draft.full_time_yoe}
                  onChange={(e) => setDraft({ ...draft, full_time_yoe: Number(e.target.value) })}
                />
              </div>
            </div>
            <div className="field" style={{ marginBlockEnd: '0.6rem' }}>
              <label htmlFor="prof-notice">Notice Period / Availability</label>
              <input
                id="prof-notice"
                type="text"
                value={draft.notice_period}
                onChange={(e) => setDraft({ ...draft, notice_period: e.target.value })}
              />
            </div>
            <div className="field" style={{ marginBlockEnd: '0.6rem' }}>
              <label htmlFor="prof-ctc">Expected Compensation (LPA)</label>
              <input
                id="prof-ctc"
                type="text"
                value={draft.expected_ctc_lpa}
                onChange={(e) => setDraft({ ...draft, expected_ctc_lpa: e.target.value })}
              />
            </div>
            <div className="field">
              <label htmlFor="prof-skills">Technical Skills (Comma-Separated)</label>
              <textarea
                id="prof-skills"
                rows={4}
                value={skillsText}
                onChange={(e) => setSkillsText(e.target.value)}
              />
            </div>
          </fieldset>
        </div>

        <button type="submit" className="primary" disabled={busy}>
          Save Profile &amp; Refresh Matches
        </button>
      </form>
    </div>
  );
}
