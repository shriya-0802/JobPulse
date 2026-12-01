import { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import {
  ArrowRight,
  ArrowUpRight,
  CheckCircle2,
  Database,
  Layers,
  MapPin,
  Pause,
  Play,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  UserCheck,
} from 'lucide-react';
import { AnimatedCounter } from './AnimatedCounter';
import { CompanyMonogram } from './MatchGauge';
import type { CandidateProfile, DashboardStats, DashboardTab, JobRecord } from '../types';

interface PipelineTelemetryProps {
  stats: DashboardStats | null;
  profile: CandidateProfile | null;
  minPackageLpa: number;
  spotlightJobs: JobRecord[];
  activeTab: DashboardTab;
  syncing: boolean;
  busyJobId: number | null;
  onSelectTab: (tab: DashboardTab) => void;
  onInspectJob: (job: JobRecord) => void;
  onStageJob: (job: JobRecord) => void;
  onSyncAll: () => void;
}

function formatSalaryPill(job: JobRecord): string {
  if (job.salary_min_lpa !== null) {
    return job.salary_max_lpa && job.salary_max_lpa > job.salary_min_lpa
      ? `${job.salary_min_lpa}–${job.salary_max_lpa} LPA`
      : `${job.salary_min_lpa} LPA`;
  }
  return job.salary_raw || 'Pay Not Listed';
}

export function PipelineTelemetry({
  stats,
  profile,
  spotlightJobs,
  activeTab,
  syncing,
  busyJobId,
  onSelectTab,
  onInspectJob,
  onStageJob,
  onSyncAll,
}: PipelineTelemetryProps) {
  const [deckIndex, setDeckIndex] = useState(0);
  const [motionPaused, setMotionPaused] = useState(false);

  const total = stats?.total_jobs ?? 0;
  const incoming = stats?.new_incoming_count ?? 0;
  const qualified = stats?.qualified_strict_count ?? 0;
  const undisclosed = stats?.undisclosed_high_match_count ?? 0;
  const acted = (stats?.staged_count ?? 0) + (stats?.applied_count ?? 0);

  useEffect(() => {
    if (spotlightJobs.length <= 1 || motionPaused) return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const id = window.setInterval(() => {
      setDeckIndex((prev) => (prev + 1) % spotlightJobs.length);
    }, 5200);
    return () => window.clearInterval(id);
  }, [spotlightJobs.length, motionPaused]);

  const activeCardJob = spotlightJobs[deckIndex % Math.max(1, spotlightJobs.length)];
  const tickerItems = spotlightJobs.length > 0 ? [...spotlightJobs, ...spotlightJobs] : [];

  function handlePrimaryExplore() {
    onSelectTab(qualified > 0 ? 'qualified' : undisclosed > 0 ? 'undisclosed' : 'incoming');
    document.getElementById('workspace-board')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  return (
    <section
      className={`atelier-hero ${motionPaused ? 'motion-paused' : ''}`}
      aria-label="JobPulse Fresher Job Assistant"
    >
      <div className="atelier-dot-grid" aria-hidden="true" />

      <div className="atelier-inner">
        <div className="atelier-split">
          {/* LEFT EDITORIAL COLUMN */}
          <div className="atelier-copy-col">
            <div className="atelier-live-pill">
              <span className="emerald-ping" aria-hidden="true" />
              <span>
                ACTIVE SEARCH &middot; {stats?.enabled_sources_count ?? 14} LIVE JOB BOARDS
              </span>
              <button
                type="button"
                className="motion-toggle-mini"
                onClick={() => setMotionPaused((prev) => !prev)}
                aria-label={motionPaused ? 'Resume live animations' : 'Pause live animations'}
                aria-pressed={motionPaused}
                title={motionPaused ? 'Resume animations' : 'Pause animations'}
              >
                {motionPaused ? <Play size={11} aria-hidden="true" /> : <Pause size={11} aria-hidden="true" />}
              </button>
            </div>

            <h1 className="atelier-headline">
              <span>Apply to the right </span>
              <em className="atelier-serif-highlight">fresher</em>
              <span> jobs automatically.</span>
            </h1>

            <p className="atelier-lead">
              Tailored for{' '}
              <strong>
                {profile?.full_name ?? 'Shriya Mohanty'} (Fresher, {profile?.internship_count ?? 2} Internships)
              </strong>
              . Collects newly posted and curated software roles across your Google Sheet and company sites, checks fit behind the scenes, and fills applications for your review.
            </p>

            <div className="atelier-cta-row">
              <button type="button" className="atelier-btn-primary" onClick={handlePrimaryExplore}>
                <span>
                  {qualified > 0
                    ? `View ${qualified} Ready Jobs`
                    : `Review ${undisclosed} Matched Jobs`}
                </span>
                <ArrowRight size={15} aria-hidden="true" />
              </button>

              <button
                type="button"
                className="atelier-btn-secondary"
                onClick={onSyncAll}
                disabled={syncing}
              >
                <RefreshCw size={15} className={syncing ? 'spin-icon' : undefined} aria-hidden="true" />
                <span>{syncing ? 'Checking for New Jobs…' : 'Check for New Jobs'}</span>
              </button>
            </div>

            {/* KINETIC LIVE SIGNAL MARQUEE */}
            {tickerItems.length > 0 && (
              <div className="ticker-shell" aria-label="Latest Matching Companies">
                <div className="ticker-label">New &amp; Matched Highlights</div>
                <div className="ticker-viewport">
                  <div className="ticker-track">
                    {tickerItems.map((job, idx) => (
                      <button
                        key={`${job.id}-${idx}`}
                        type="button"
                        className="ticker-chip"
                        onClick={() => onInspectJob(job)}
                      >
                        <span className="ticker-dot" aria-hidden="true" />
                        <strong>{job.company}</strong>
                        <span className="ticker-sep">&middot;</span>
                        <span>{job.title}</span>
                        <span className="ticker-score">{Math.round(job.match_score)}%</span>
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* RIGHT KINETIC ARTWORK + INTERACTIVE CARD DECK COLUMN */}
          <div className="atelier-stage-col">
            <div className="studio-frame">
              <img
                src="/images/hero-career.jpg"
                alt="Illustration of automated job matching and application preparation"
                width={1200}
                height={896}
                fetchPriority="high"
                decoding="async"
                className="studio-artwork"
              />

              {/* Floating Candidate Passport Badge (Top Left) */}
              <motion.div
                className="passport-sticker"
                animate={motionPaused ? undefined : { y: [0, -5, 0] }}
                transition={{ duration: 4.2, repeat: Infinity, ease: 'easeInOut' }}
              >
                <img
                  src="/images/shriya-avatar.jpg"
                  alt="Shriya Mohanty"
                  width={38}
                  height={38}
                  className="passport-avatar"
                />
                <div className="passport-meta">
                  <strong>{profile?.full_name ?? 'Shriya Mohanty'}</strong>
                  <span>
                    VIT &apos;{String(profile?.graduation_year ?? 2026).slice(-2)} &middot; CGPA{' '}
                    {profile?.cgpa ?? 8.23} &middot; {profile?.internship_count ?? 2} Internships
                  </span>
                </div>
                <span className="passport-verified" title="Fresher Profile Active">
                  <ShieldCheck size={14} aria-hidden="true" />
                </span>
              </motion.div>

              {/* Interactive Cycling Match Card Deck (Bottom Anchored) */}
              {activeCardJob && (
                <div className="deck-stage">
                  <AnimatePresence mode="wait">
                    <motion.div
                      key={activeCardJob.id}
                      initial={{ opacity: 0, y: 12, scale: 0.98 }}
                      animate={{ opacity: 1, y: 0, scale: 1 }}
                      exit={{ opacity: 0, y: -10, scale: 0.98 }}
                      transition={{ duration: 0.25, ease: 'easeOut' }}
                      className="deck-card"
                    >
                      <div className="deck-card-top">
                        <div className="deck-company-row">
                          <CompanyMonogram company={activeCardJob.company} />
                          <div>
                            <div className="deck-company-name">
                              {activeCardJob.company}
                              <span className="deck-match-pill">
                                <Sparkles size={11} aria-hidden="true" />
                                {Math.round(activeCardJob.match_score)}% Match
                              </span>
                            </div>
                            <div className="deck-role-title">{activeCardJob.title}</div>
                          </div>
                        </div>
                        <button
                          type="button"
                          className="deck-cycle-btn"
                          onClick={() =>
                            setDeckIndex((prev) => (prev + 1) % Math.max(1, spotlightJobs.length))
                          }
                          title="Next matching job"
                        >
                          {deckIndex + 1}/{spotlightJobs.length} Next &rarr;
                        </button>
                      </div>

                      <div className="deck-tags">
                        <span className="badge info">
                          <MapPin size={10} aria-hidden="true" /> {activeCardJob.location}
                        </span>
                        <span
                          className={`badge ${
                            activeCardJob.package_status === 'verified_gt_min' ? 'ok' : 'warn'
                          }`}
                        >
                          {formatSalaryPill(activeCardJob)}
                        </span>
                        <span className="badge ok">Fresher Friendly</span>
                      </div>

                      <div className="deck-actions">
                        <div style={{ display: 'flex', gap: '0.4rem' }}>
                          <button
                            type="button"
                            className="subtle-btn"
                            onClick={() => onInspectJob(activeCardJob)}
                          >
                            Details <ArrowUpRight size={13} aria-hidden="true" />
                          </button>
                          <a
                            href={activeCardJob.direct_ats_url ?? activeCardJob.apply_url}
                            target="_blank"
                            rel="noreferrer"
                            className="btn-link subtle-btn"
                          >
                            Open Link
                          </a>
                        </div>
                        <button
                          type="button"
                          className="primary compact-primary"
                          disabled={busyJobId === activeCardJob.id || activeCardJob.application_status === 'applied'}
                          onClick={() => onStageJob(activeCardJob)}
                        >
                          {busyJobId === activeCardJob.id
                            ? 'Applying…'
                            : activeCardJob.application_status === 'applied'
                              ? 'Applied'
                              : 'Apply Now'}
                        </button>
                      </div>
                    </motion.div>
                  </AnimatePresence>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* BOTTOM 4 USER-FRIENDLY OVERVIEW TILES */}
        <div className="bento-kpi-grid" role="group" aria-label="Job Overview">
          <motion.button
            type="button"
            whileHover={motionPaused ? undefined : { y: -3 }}
            className={`bento-kpi-card emerald ${activeTab === 'qualified' ? 'active' : ''}`}
            onClick={() => onSelectTab('qualified')}
          >
            <div className="bento-kpi-top">
              <span className="bento-kpi-icon emerald">
                <CheckCircle2 size={16} aria-hidden="true" />
              </span>
              <span className="bento-kpi-tag">Salary Verified</span>
            </div>
            <div className="bento-kpi-num">
              <AnimatedCounter value={qualified} />
            </div>
            <div className="bento-kpi-label">Ready to Apply</div>
          </motion.button>

          <motion.button
            type="button"
            whileHover={motionPaused ? undefined : { y: -3 }}
            className={`bento-kpi-card cobalt ${activeTab === 'incoming' ? 'active' : ''}`}
            onClick={() => onSelectTab('incoming')}
          >
            <div className="bento-kpi-top">
              <span className="bento-kpi-icon cobalt">
                <Layers size={16} aria-hidden="true" />
              </span>
              <span className="bento-kpi-tag">Recently Added</span>
            </div>
            <div className="bento-kpi-num">
              <AnimatedCounter value={incoming} />
            </div>
            <div className="bento-kpi-label">New Job Postings</div>
          </motion.button>

          <motion.button
            type="button"
            whileHover={motionPaused ? undefined : { y: -3 }}
            className={`bento-kpi-card terracotta ${activeTab === 'undisclosed' ? 'active' : ''}`}
            onClick={() => onSelectTab('undisclosed')}
          >
            <div className="bento-kpi-top">
              <span className="bento-kpi-icon terracotta">
                <UserCheck size={16} aria-hidden="true" />
              </span>
              <span className="bento-kpi-tag">Check Salary</span>
            </div>
            <div className="bento-kpi-num">
              <AnimatedCounter value={undisclosed} />
            </div>
            <div className="bento-kpi-label">Matched Roles</div>
          </motion.button>

          <motion.button
            type="button"
            whileHover={motionPaused ? undefined : { y: -3 }}
            className={`bento-kpi-card ink ${activeTab === 'all' ? 'active' : ''}`}
            onClick={() => onSelectTab('all')}
          >
            <div className="bento-kpi-top">
              <span className="bento-kpi-icon ink">
                <Database size={16} aria-hidden="true" />
              </span>
              <span className="bento-kpi-tag">{acted} Prepared</span>
            </div>
            <div className="bento-kpi-num">
              <AnimatedCounter value={total} />
              <span className="bento-plus">+</span>
            </div>
            <div className="bento-kpi-label">All Discovered Jobs</div>
          </motion.button>
        </div>
      </div>
    </section>
  );
}
