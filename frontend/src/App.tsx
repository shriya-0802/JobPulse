import { useCallback, useEffect, useState } from 'react';
import { AnimatePresence, MotionConfig, motion } from 'motion/react';
import {
  ArrowUpRight,
  LayoutGrid,
  Menu,
  Plus,
  RefreshCw,
  Search,
  Table2,
  X,
  Zap,
} from 'lucide-react';
import { api } from './api';
import { ApplicationsView } from './components/ApplicationsView';
import { CommandSearchDialog } from './components/CommandSearchDialog';
import { IngestJobDialog } from './components/IngestJobDialog';
import { JobCardsWorkspace } from './components/JobCardsWorkspace';
import { JobDetailDialog } from './components/JobDetailDialog';
import { JobsTable } from './components/JobsTable';
import { LiveBridgeDialog } from './components/LiveBridgeDialog';
import { PipelineTelemetry } from './components/PipelineTelemetry';
import { ProfileRadarGraphic } from './components/ProfileRadarGraphic';
import { ProfileView } from './components/ProfileView';
import { SourcesAndPolicyView } from './components/SourcesAndPolicyView';
import type {
  ActivityEntry,
  ApplicationAttempt,
  CandidateProfile,
  DashboardStats,
  DashboardTab,
  FilterPolicy,
  JobRecord,
  JobSource,
} from './types';

export function App() {
  const [activeTab, setActiveTab] = useState<DashboardTab>('qualified');
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [jobs, setJobs] = useState<JobRecord[]>([]);
  const [spotlightJobs, setSpotlightJobs] = useState<JobRecord[]>([]);
  const [jobsTotal, setJobsTotal] = useState(0);
  const [sources, setSources] = useState<JobSource[]>([]);
  const [profile, setProfile] = useState<CandidateProfile | null>(null);
  const [policy, setPolicy] = useState<FilterPolicy | null>(null);
  const [attempts, setAttempts] = useState<ApplicationAttempt[]>([]);
  const [activity, setActivity] = useState<ActivityEntry[]>([]);

  const [searchQuery, setSearchQuery] = useState('');
  const [sourceFilter, setSourceFilter] = useState('');
  const [discoveryFilter, setDiscoveryFilter] = useState('');
  const [sseConnected, setSseConnected] = useState(false);

  const [syncing, setSyncing] = useState(false);
  const [runningAutoApply, setRunningAutoApply] = useState(false);
  const [busyJobId, setBusyJobId] = useState<number | null>(null);
  const [selectedJob, setSelectedJob] = useState<JobRecord | null>(null);
  const [modalJob, setModalJob] = useState<JobRecord | null>(null);
  const [viewMode, setViewMode] = useState<'cards' | 'table'>('cards');
  const [ingestOpen, setIngestOpen] = useState(false);
  const [findOpen, setFindOpen] = useState(false);
  const [bridgeOpen, setBridgeOpen] = useState(false);
  const [desktopAlerts, setDesktopAlerts] = useState(false);
  const [liveArrival, setLiveArrival] = useState<{
    id: number | null;
    company: string;
    title: string;
    location?: string;
    salary_raw?: string;
  } | null>(null);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [toast, setToast] = useState<{ msg: string; tone: 'ok' | 'err' | 'info' } | null>(null);

  const notify = useCallback((msg: string, tone: 'ok' | 'err' | 'info' = 'info') => {
    setToast({ msg, tone });
  }, []);

  async function handleToggleDesktopAlerts() {
    if (desktopAlerts) {
      setDesktopAlerts(false);
      notify('Desktop notifications paused.', 'info');
      return;
    }
    if (typeof window === 'undefined' || typeof Notification === 'undefined') {
      notify('Desktop notifications are not supported in this browser.', 'info');
      return;
    }
    const perm = Notification.permission === 'granted' ? 'granted' : await Notification.requestPermission();
    if (perm === 'granted') {
      setDesktopAlerts(true);
      notify('Desktop notifications enabled for newly arriving jobs.', 'ok');
    } else {
      notify('Notification permission was declined by your browser.', 'err');
    }
  }

  const loadJobs = useCallback(async () => {
    const apiTab =
      activeTab === 'qualified'
        ? 'qualified'
        : activeTab === 'incoming'
          ? 'incoming'
          : activeTab === 'undisclosed'
            ? 'undisclosed'
            : 'all';
    const res = await api.listJobs({
      tab: apiTab,
      search: searchQuery,
      source_type: sourceFilter,
      discovery: discoveryFilter,
      limit: 200,
    });
    setJobs(res.items);
    setJobsTotal(res.total);
  }, [activeTab, searchQuery, sourceFilter, discoveryFilter]);

  const loadSpotlight = useCallback(async () => {
    try {
      const [qRes, uRes] = await Promise.all([
        api.listJobs({ tab: 'qualified', limit: 4 }),
        api.listJobs({ tab: 'undisclosed', limit: 20 }),
      ]);
      const sortedU = [...uRes.items].sort(
        (a, b) =>
          b.match_score - a.match_score ||
          Number(b.source_type === 'google_sheet') - Number(a.source_type === 'google_sheet') ||
          Number(Boolean(b.direct_ats_provider)) - Number(Boolean(a.direct_ats_provider)),
      );
      const merged: JobRecord[] = [...qRes.items];
      const seenCompanies = new Set<string>(merged.map((m) => m.company.trim().toLowerCase()));
      for (const item of sortedU) {
        const compKey = item.company.trim().toLowerCase();
        if (!merged.some((m) => m.id === item.id) && !seenCompanies.has(compKey)) {
          merged.push(item);
          seenCompanies.add(compKey);
        }
      }
      setSpotlightJobs(merged.slice(0, 6));
    } catch {
      setSpotlightJobs([]);
    }
  }, []);

  const refreshAll = useCallback(async () => {
    try {
      const [s, srcList, prof, pol, apps, act] = await Promise.all([
        api.getStats(),
        api.listSources(),
        api.getProfile(),
        api.getPolicy(),
        api.listApplications(),
        api.listActivity(),
      ]);
      setStats(s);
      setSources(srcList);
      setProfile(prof);
      setPolicy(pol);
      setAttempts(apps);
      setActivity(act);
      await Promise.all([loadJobs(), loadSpotlight()]);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to load dashboard data', 'err');
    }
  }, [loadJobs, loadSpotlight, notify]);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setFindOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  useEffect(() => {
    const es = new EventSource('/api/events/stream');
    es.onopen = () => setSseConnected(true);
    es.onerror = () => setSseConnected(false);
    es.onmessage = (ev) => {
      try {
        const parsed = JSON.parse(ev.data) as {
          type: string;
          payload?: {
            status?: string;
            company?: string;
            title?: string;
            error_message?: string;
            jobs?: Array<{
              id?: number | null;
              company?: string;
              title?: string;
              location?: string;
              salary_raw?: string;
            }>;
          };
        };
        if (parsed.type === 'job_arrived') {
          const first = parsed.payload?.jobs?.[0];
          if (first && first.company && first.title) {
            setLiveArrival({
              id: first.id ?? null,
              company: first.company,
              title: first.title,
              location: first.location,
              salary_raw: first.salary_raw,
            });
            if (desktopAlerts && typeof Notification !== 'undefined' && Notification.permission === 'granted') {
              new Notification(`New Job Arrived: ${first.company}`, {
                body: `${first.title}${first.salary_raw ? ` (${first.salary_raw})` : ''}`,
              });
            }
          }
        } else if (parsed.type === 'apply_finished' && parsed.payload?.company) {
          const { status, company, title, error_message } = parsed.payload;
          if (status === 'applied') {
            notify(
              `Auto-Applied: ${company} — ${title ?? ''}. Check your inbox (${profile?.email ?? 'email'}) for company confirmation.`,
              'ok',
            );
            if (desktopAlerts && typeof Notification !== 'undefined' && Notification.permission === 'granted') {
              new Notification(`Auto-Applied: ${company}`, {
                body: `Submitted ${title ?? ''} — confirmation sent by company to your inbox.`,
              });
            }
          } else {
            notify(
              `${company}: ${status?.replace(/_/g, ' ') ?? 'prepared'}${error_message ? ` — ${error_message}` : ''}`,
              'info',
            );
          }
        }
        if (parsed.type !== 'connected') {
          void refreshAll();
        }
      } catch {
        // ignore keepalive parse
      }
    };
    return () => es.close();
  }, [refreshAll, desktopAlerts, notify, profile?.email]);

  async function handleSyncAll() {
    setSyncing(true);
    notify('Checking your Google Sheet and company job boards for new roles…', 'info');
    try {
      const res = await api.syncAll();
      const errNote = res.errors.length > 0 ? ` (${res.errors.length} feed warning(s))` : '';
      notify(
        `Refresh complete: ${res.total_processed} roles checked, ${res.new_discovered} new, ${res.qualified_new_ids.length} ready to apply${errNote}.`,
        res.errors.length > 0 ? 'info' : 'ok',
      );
      await refreshAll();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Refresh failed', 'err');
    } finally {
      setSyncing(false);
    }
  }

  async function handleRunAutoApply() {
    setRunningAutoApply(true);
    try {
      const res = await api.runAutomationCycle();
      notify(`Auto-apply run finished: processed ${res.processed} matching job(s).`, 'ok');
      await refreshAll();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Auto-apply run failed', 'err');
    } finally {
      setRunningAutoApply(false);
    }
  }

  async function handleQuickStage(job: JobRecord) {
    setBusyJobId(job.id);
    try {
      const res = await api.applyToJob(job.id, 'live_submit');
      if (res.status === 'applied') {
        notify(
          `Applied to ${job.company} — ${job.title}! Confirmation email will arrive at ${profile?.email ?? 'your inbox'}.`,
          'ok',
        );
      } else {
        notify(
          `${job.company}: ${res.status.replace(/_/g, ' ')}${res.error_message ? ` — ${res.error_message}` : ''}`,
          'info',
        );
      }
      await refreshAll();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Could not submit application', 'err');
    } finally {
      setBusyJobId(null);
    }
  }

  function handleSearchSubmit(e: React.FormEvent) {
    e.preventDefault();
    void loadJobs();
  }

  function selectTab(tab: DashboardTab) {
    setActiveTab(tab);
    setMobileMenuOpen(false);
  }

  const navItems: Array<{ id: DashboardTab; label: string; badge?: number }> = [
    { id: 'qualified', label: 'Ready', badge: stats?.qualified_strict_count ?? 0 },
    { id: 'incoming', label: 'New Jobs', badge: stats?.new_incoming_count ?? 0 },
    { id: 'undisclosed', label: 'Matches', badge: stats?.undisclosed_high_match_count ?? 0 },
    { id: 'applications', label: 'Applied', badge: (stats?.staged_count ?? 0) + (stats?.applied_count ?? 0) },
    { id: 'all', label: 'All Jobs' },
    { id: 'sources', label: 'Settings' },
    { id: 'profile', label: 'Profile' },
  ];

  const tabHeadings: Record<DashboardTab, { kicker: string; title: string; subtitle: string }> = {
    qualified: {
      kicker: 'Salary Confirmed',
      title: 'Ready to Apply',
      subtitle: 'Fresher openings that meet all your skill, location, and compensation preferences.',
    },
    incoming: {
      kicker: 'Fresh Updates',
      title: 'New Job Postings',
      subtitle: 'Recently added openings from your Google Sheet, company boards, and manual additions.',
    },
    undisclosed: {
      kicker: 'Strong Profile Fit',
      title: 'Matched Jobs — Check Salary Details',
      subtitle: 'Fresher tech roles matching your skills where the post did not list compensation yet. Verify salary or prepare a form anytime.',
    },
    all: {
      kicker: 'Complete Feed',
      title: 'All Discovered Jobs',
      subtitle: 'Every role checked across your job sheet and company websites along with fit status.',
    },
    applications: {
      kicker: 'Application Tracker',
      title: 'Prepared & Submitted Applications',
      subtitle: 'Review auto-filled application forms, preview captures, and submission updates.',
    },
    sources: {
      kicker: 'Boards & Rules',
      title: 'Connected Feeds & Preferences',
      subtitle: 'Customize your Google Sheet link, company career feeds, experience settings, and auto-apply behavior.',
    },
    profile: {
      kicker: 'Resume & Identity',
      title: `${profile?.full_name ?? 'Shriya Mohanty'} — Candidate Profile`,
      subtitle: 'Your contact details, education, resume PDF, and skills used when filling forms.',
    },
  };

  const isJobTableTab =
    activeTab === 'qualified' || activeTab === 'incoming' || activeTab === 'undisclosed' || activeTab === 'all';

  return (
    <MotionConfig reducedMotion="user">
      <div className="arch-shell">
        <header className="atelier-navbar">
          <div className="atelier-navbar-inner">
            <a
              href="#top"
              className="atelier-brand"
              onClick={(e) => {
                e.preventDefault();
                selectTab('qualified');
                window.scrollTo({ top: 0, behavior: 'smooth' });
              }}
            >
              <span className="atelier-logo-mark" aria-hidden="true">
                <svg viewBox="0 0 28 28" width="18" height="18" fill="none">
                  <path
                    d="M4.5 15h4.2l2.6-6.8L14.5 21l2.8-8.2 1.9 2.2h4.3"
                    stroke="#ffffff"
                    strokeWidth="2.3"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </span>
              <span className="atelier-brand-copy">
                <strong>JobPulse</strong>
                <span>Fresher Career Studio</span>
              </span>
            </a>

            <nav className="floating-pill-dock" aria-label="Primary Navigation">
              {navItems.map((item) => {
                const isActive = activeTab === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    id={`tab-${item.id}`}
                    className={`pill-dock-item ${isActive ? 'active' : ''}`}
                    aria-current={isActive ? 'page' : undefined}
                    onClick={() => selectTab(item.id)}
                  >
                    {isActive && (
                      <motion.span
                        layoutId="dock-active-pill"
                        className="dock-active-bg"
                        transition={{ type: 'spring', stiffness: 420, damping: 32 }}
                      />
                    )}
                    <span className="pill-dock-text">{item.label}</span>
                    {item.badge !== undefined && item.badge > 0 && (
                      <span className="pill-dock-badge">{item.badge}</span>
                    )}
                  </button>
                );
              })}
            </nav>

            <div className="atelier-nav-right">
              <button
                type="button"
                className="find-trigger-btn"
                onClick={() => setFindOpen(true)}
                aria-label="Quick find jobs (Command + K)"
              >
                <Search size={14} aria-hidden="true" />
                <span>Search</span>
                <kbd>⌘K</kbd>
              </button>

              <button
                type="button"
                className="nav-status-link"
                onClick={() => setBridgeOpen(true)}
                title="Zero-Click Auto-Apply, Watch Speed, Gmail Alerts & Webhook Bridge"
              >
                <span className={`live-dot ${sseConnected ? 'online' : ''}`} aria-hidden="true" />
                <span>{policy?.auto_apply_enabled ? 'Autopilot ON' : 'Live Watch'}</span>
              </button>

              <button
                type="button"
                className="nav-status-link"
                onClick={() => setIngestOpen(true)}
                title="Add a job opportunity manually"
              >
                <span>+ Add Job</span>
              </button>

              <button
                type="button"
                className="cta-terracotta-btn"
                onClick={() => void handleRunAutoApply()}
                disabled={runningAutoApply}
              >
                <span>{runningAutoApply ? 'Applying…' : 'Auto-Apply'}</span>
                <ArrowUpRight size={15} aria-hidden="true" />
              </button>

              <button
                type="button"
                className="mobile-menu-toggle"
                aria-expanded={mobileMenuOpen}
                aria-label={mobileMenuOpen ? 'Close menu' : 'Open navigation menu'}
                onClick={() => setMobileMenuOpen((prev) => !prev)}
              >
                {mobileMenuOpen ? <X size={19} /> : <Menu size={19} />}
              </button>
            </div>
          </div>

          {mobileMenuOpen && (
            <div className="mobile-nav-drawer" aria-label="Mobile Navigation">
              {navItems.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={`mobile-nav-item ${activeTab === item.id ? 'active' : ''}`}
                  onClick={() => selectTab(item.id)}
                >
                  <span>{item.label}</span>
                  {item.badge !== undefined && <span className="pill-dock-badge">{item.badge}</span>}
                </button>
              ))}
              <div className="mobile-nav-actions">
                <button type="button" onClick={() => { setBridgeOpen(true); setMobileMenuOpen(false); }}>
                  <Zap size={14} /> Live Alerts
                </button>
                <button type="button" onClick={() => setIngestOpen(true)}>
                  <Plus size={14} /> Add a Job
                </button>
                <button type="button" onClick={() => void handleSyncAll()} disabled={syncing}>
                  <RefreshCw size={14} /> {syncing ? 'Checking…' : 'Check for New Jobs'}
                </button>
              </div>
            </div>
          )}
        </header>

        {isJobTableTab ? (
          <PipelineTelemetry
            stats={stats}
            profile={profile}
            minPackageLpa={policy?.min_package_lpa ?? 8}
            spotlightJobs={spotlightJobs}
            activeTab={activeTab}
            syncing={syncing}
            busyJobId={busyJobId}
            onSelectTab={(tab) => {
              selectTab(tab);
              document.getElementById('workspace-board')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
            }}
            onInspectJob={(j) => setModalJob(j)}
            onStageJob={(j) => void handleQuickStage(j)}
            onSyncAll={() => void handleSyncAll()}
          />
        ) : (
          <section className="atelier-subhero" aria-label={tabHeadings[activeTab].title}>
            <div className="atelier-dot-grid" aria-hidden="true" />
            <div className="atelier-subhero-inner">
              <span className="section-kicker">{tabHeadings[activeTab].kicker}</span>
              <h1 className="atelier-subhero-title">{tabHeadings[activeTab].title}</h1>
              <p className="atelier-subhero-sub">{tabHeadings[activeTab].subtitle}</p>
            </div>
          </section>
        )}

        <main id="workspace-board" className="workspace-container">
          <AnimatePresence>
            {liveArrival && (
              <motion.div
                initial={{ opacity: 0, y: -8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                className="arrival-live-banner"
                role="status"
                aria-live="polite"
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', flexWrap: 'wrap' }}>
                  <span className="badge ok">Just Arrived</span>
                  <strong>{liveArrival.company}</strong>
                  <span>&mdash; {liveArrival.title}</span>
                  {liveArrival.salary_raw && <span className="badge info">{liveArrival.salary_raw}</span>}
                </div>
                <div style={{ display: 'flex', gap: '0.45rem' }}>
                  {liveArrival.id && (
                    <button
                      type="button"
                      className="primary compact-primary"
                      onClick={() => {
                        void api.getJobDetail(liveArrival.id!).then((r) => setModalJob(r.job));
                      }}
                    >
                      View Job
                    </button>
                  )}
                  <button type="button" className="subtle-btn" onClick={() => setLiveArrival(null)}>
                    Dismiss
                  </button>
                </div>
              </motion.div>
            )}
          </AnimatePresence>

          {toast && (
            <div role="status" aria-live="polite" className={`banner-toast ${toast.tone}`}>
              <span>{toast.msg}</span>
              <button type="button" onClick={() => setToast(null)}>
                Dismiss
              </button>
            </div>
          )}

          <AnimatePresence mode="wait">
            {isJobTableTab && (
              <motion.section
                key={`table-${activeTab}`}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={{ duration: 0.2 }}
                className="workspace-section"
              >
                <div className="section-editorial-head">
                  <div>
                    <span className="section-kicker">{tabHeadings[activeTab].kicker}</span>
                    <h2 className="section-heading">{tabHeadings[activeTab].title}</h2>
                  </div>
                  <div className="section-quick-pills" role="tablist" aria-label="Dataset Subset">
                    {(['qualified', 'incoming', 'undisclosed', 'all'] as const).map((tabKey) => (
                      <button
                        key={tabKey}
                        type="button"
                        role="tab"
                        aria-selected={activeTab === tabKey}
                        className={`subset-pill ${activeTab === tabKey ? 'active' : ''}`}
                        onClick={() => selectTab(tabKey)}
                      >
                        {tabKey === 'qualified'
                          ? `Ready (${stats?.qualified_strict_count ?? 0})`
                          : tabKey === 'incoming'
                            ? `New Jobs (${stats?.new_incoming_count ?? 0})`
                            : tabKey === 'undisclosed'
                              ? `Matches (${stats?.undisclosed_high_match_count ?? 0})`
                              : `All (${(stats?.total_jobs ?? 0).toLocaleString()})`}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="panel-card">
                  <search>
                    <form className="toolbar-form" onSubmit={handleSearchSubmit}>
                      <div className="field grow">
                        <label htmlFor="job-search">Search Company, Role, Skill, or City</label>
                        <input
                          id="job-search"
                          type="search"
                          placeholder="e.g., Rubrik, Numrah, Python, Spring Boot, React, Bengaluru..."
                          value={searchQuery}
                          onChange={(e) => setSearchQuery(e.target.value)}
                        />
                      </div>
                      <div className="field">
                        <label htmlFor="src-filter">Source</label>
                        <select
                          id="src-filter"
                          value={sourceFilter}
                          onChange={(e) => setSourceFilter(e.target.value)}
                        >
                          <option value="">All Feeds</option>
                          <option value="google_sheet">Google Sheet</option>
                          <option value="jobfound">Jobfound India</option>
                          <option value="instahyre">Instahyre</option>
                          <option value="unstop">Unstop</option>
                          <option value="internshala">Internshala</option>
                          <option value="greenhouse">Greenhouse</option>
                          <option value="lever">Lever</option>
                          <option value="ashby">Ashby</option>
                          <option value="remotive">Remotive</option>
                          <option value="himalayas">Himalayas</option>
                          <option value="arbeitnow">Arbeitnow</option>
                          <option value="webhook">Added Manually</option>
                        </select>
                      </div>
                      <div className="field">
                        <label htmlFor="disc-filter">Posted</label>
                        <select
                          id="disc-filter"
                          value={discoveryFilter}
                          onChange={(e) => setDiscoveryFilter(e.target.value)}
                        >
                          <option value="">All Dates</option>
                          <option value="new_incoming">New Only</option>
                          <option value="present">Earlier Listings</option>
                        </select>
                      </div>
                      <button type="submit" className="primary">
                        Filter
                      </button>

                      <div className="view-switch" role="group" aria-label="Layout View">
                        <button
                          type="button"
                          className={viewMode === 'cards' ? 'active' : ''}
                          onClick={() => setViewMode('cards')}
                        >
                          <LayoutGrid size={14} aria-hidden="true" />
                          Cards
                        </button>
                        <button
                          type="button"
                          className={viewMode === 'table' ? 'active' : ''}
                          onClick={() => setViewMode('table')}
                        >
                          <Table2 size={14} aria-hidden="true" />
                          Table
                        </button>
                      </div>
                    </form>
                  </search>

                  {viewMode === 'cards' && jobs.length > 0 ? (
                    <JobCardsWorkspace
                      jobs={jobs}
                      selectedJob={selectedJob}
                      onSelectJob={(j) => setSelectedJob(j)}
                      onUpdated={(updatedJob) => {
                        if (updatedJob) setSelectedJob(updatedJob);
                        void refreshAll();
                      }}
                      onNotify={notify}
                      onQuickStage={(j) => void handleQuickStage(j)}
                      busyJobId={busyJobId}
                    />
                  ) : (
                    <JobsTable
                      jobs={jobs}
                      total={jobsTotal}
                      caption={tabHeadings[activeTab].title}
                      onInspect={(j) => setModalJob(j)}
                      onQuickStage={(j) => void handleQuickStage(j)}
                      busyJobId={busyJobId}
                    />
                  )}

                  {activeTab === 'qualified' && jobsTotal === 0 && (stats?.undisclosed_high_match_count ?? 0) > 0 && (
                    <div className="prism-callout">
                      <img
                        src="/images/filter-prism.jpg"
                        alt="Precision fresher filter graphic"
                        width={1024}
                        height={1024}
                        loading="lazy"
                        decoding="async"
                        className="prism-art"
                      />
                      <div>
                        <strong>
                          {stats?.undisclosed_high_match_count} fresher roles match your profile in Bengaluru &amp; Remote
                        </strong>
                        <p className="hint" style={{ margin: '0.25rem 0 0' }}>
                          Companies like Rubrik, Numrah, and GitLab did not list salary details in their post yet. Open any match to review details or prepare an application right away.
                        </p>
                      </div>
                      <button type="button" className="primary" onClick={() => selectTab('undisclosed')}>
                        View {stats?.undisclosed_high_match_count} Matches
                      </button>
                    </div>
                  )}
                </div>
              </motion.section>
            )}

            {activeTab === 'applications' && (
              <motion.div
                key="applications"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={{ duration: 0.2 }}
              >
                <ApplicationsView attempts={attempts} activity={activity} />
              </motion.div>
            )}

            {activeTab === 'sources' && policy && (
              <motion.div
                key="sources"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={{ duration: 0.2 }}
              >
                <SourcesAndPolicyView
                  sources={sources}
                  policy={policy}
                  onRefresh={() => void refreshAll()}
                  onNotify={notify}
                />
              </motion.div>
            )}

            {activeTab === 'profile' && profile && (
              <motion.div
                key="profile"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={{ duration: 0.2 }}
                style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}
              >
                <div className="profile-hero-grid">
                  <div className="panel-card profile-identity-banner">
                    <img
                      src="/images/shriya-avatar.jpg"
                      alt="Shriya Mohanty portrait"
                      width={112}
                      height={112}
                      className="profile-hero-avatar"
                    />
                    <div>
                      <span className="eyebrow">Candidate Profile</span>
                      <h2 style={{ margin: '0.15rem 0', fontSize: '1.35rem' }}>{profile.full_name}</h2>
                      <p className="hint" style={{ margin: 0 }}>{profile.headline}</p>
                      <div className="skill-tags" style={{ marginTop: '0.6rem' }}>
                        <span className="badge ok">Fresher</span>
                        <span className="badge info">{profile.internship_count} Internships</span>
                        <span className="badge">VIT Chennai &apos;{String(profile.graduation_year).slice(-2)}</span>
                        <span className="badge">CGPA {profile.cgpa}</span>
                      </div>
                    </div>
                  </div>
                  <ProfileRadarGraphic profile={profile} />
                </div>
                <ProfileView
                  profile={profile}
                  onUpdated={() => void refreshAll()}
                  onNotify={notify}
                />
              </motion.div>
            )}
          </AnimatePresence>
        </main>

        <footer className="site-footer">
          <div className="site-footer-inner">
            <div>
              <strong>JobPulse</strong>
              <span className="hint" style={{ marginLeft: '0.65rem' }}>
                Personalized Fresher Job Assistant &amp; Auto-Apply Studio
              </span>
            </div>
            <div className="hint">
              {stats?.enabled_sources_count ?? 14} Connected Job Feeds
            </div>
          </div>
        </footer>

        <CommandSearchDialog
          open={findOpen}
          onClose={() => setFindOpen(false)}
          onSelectJob={(job) => setModalJob(job)}
          onSwitchTab={(tab) => selectTab(tab)}
        />

        <JobDetailDialog
          job={modalJob}
          onClose={() => setModalJob(null)}
          onUpdated={(updatedJob) => {
            if (updatedJob) setModalJob(updatedJob);
            void refreshAll();
          }}
          onNotify={notify}
        />

        <IngestJobDialog
          open={ingestOpen}
          onClose={() => setIngestOpen(false)}
          onIngested={() => void refreshAll()}
          onNotify={notify}
        />

        <LiveBridgeDialog
          open={bridgeOpen}
          policy={policy}
          sseConnected={sseConnected}
          desktopAlerts={desktopAlerts}
          onToggleDesktopAlerts={() => void handleToggleDesktopAlerts()}
          onClose={() => setBridgeOpen(false)}
          onUpdated={() => void refreshAll()}
          onNotify={notify}
        />
      </div>
    </MotionConfig>
  );
}

export default App;
