import { useEffect, useRef, useState } from 'react';
import { Bell, Copy, Send, X, Zap } from 'lucide-react';
import { api } from '../api';
import type { FilterPolicy } from '../types';

interface LiveBridgeDialogProps {
  open: boolean;
  policy: FilterPolicy | null;
  sseConnected: boolean;
  desktopAlerts: boolean;
  onToggleDesktopAlerts: () => void;
  onClose: () => void;
  onUpdated: () => void;
  onNotify: (msg: string, tone: 'ok' | 'err' | 'info') => void;
}

export function LiveBridgeDialog({
  open,
  policy,
  sseConnected,
  desktopAlerts,
  onToggleDesktopAlerts,
  onClose,
  onUpdated,
  onNotify,
}: LiveBridgeDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [rawAlertText, setRawAlertText] = useState('');
  const [busy, setBusy] = useState(false);

  const origin = typeof window !== 'undefined' ? window.location.origin : 'http://127.0.0.1:8000';
  const webhookUrl = `${origin}/api/webhooks/incoming`;

  const appsScriptCode = `function forwardJobAlertsToJobPulse() {
  var q = 'is:unread (from:linkedin.com OR from:naukri.com OR from:foundit.in OR from:unstop.com)';
  var threads = GmailApp.search(q, 0, 10);
  for (var i = 0; i < threads.length; i++) {
    var msg = threads[i].getMessages().pop();
    UrlFetchApp.fetch('${webhookUrl}', {
      method: 'post',
      contentType: 'application/json',
      payload: JSON.stringify({
        subject: msg.getSubject(),
        body: msg.getPlainBody().slice(0, 6000),
        source_name: 'Gmail Alert'
      })
    });
    threads[i].markRead();
  }
}`;

  const bookmarkletHref = `javascript:(()=>{fetch('${webhookUrl}',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({page_title:document.title,url:location.href,raw_text:document.body.innerText.slice(0,4000),source_name:'Browser Clipper'})}).then(()=>alert('Sent to JobPulse!')).catch(()=>alert('Open JobPulse first'));})()`;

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

  async function setWatchSpeed(seconds: number) {
    if (!policy) return;
    setBusy(true);
    try {
      await api.updatePolicy({ ...policy, poll_interval_seconds: seconds });
      onNotify(
        seconds <= 60
          ? `Live watch active: automatically checking feeds every ${seconds} seconds.`
          : `Auto-check interval set to every ${Math.round(seconds / 60)} minutes.`,
        'ok',
      );
      onUpdated();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Could not update watch interval', 'err');
    } finally {
      setBusy(false);
    }
  }

  async function handleQuickAlertPush(e: React.FormEvent) {
    e.preventDefault();
    if (!rawAlertText.trim()) return;
    setBusy(true);
    try {
      const res = await api.pushWebhook({
        raw_text: rawAlertText,
        source_name: 'Instant Alert Paste',
      });
      setRawAlertText('');
      const item = res.arrivals[0];
      onNotify(
        item
          ? `Delivered live: ${item.company} — ${item.title}`
          : `Processed ${res.processed} incoming job alert(s).`,
        'ok',
      );
      onUpdated();
      dialogRef.current?.close();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Could not parse job alert text', 'err');
    } finally {
      setBusy(false);
    }
  }

  async function copyText(text: string, label: string) {
    try {
      await navigator.clipboard.writeText(text);
      onNotify(`${label} copied to clipboard.`, 'ok');
    } catch {
      onNotify('Copy failed — please select and copy manually.', 'err');
    }
  }

  async function toggleAutopilotSubmit() {
    if (!policy) return;
    setBusy(true);
    try {
      const nextEnabled = !policy.auto_apply_enabled;
      await api.updatePolicy({
        ...policy,
        auto_apply_enabled: nextEnabled,
        auto_apply_mode: nextEnabled ? 'live_submit' : policy.auto_apply_mode,
      });
      onNotify(
        nextEnabled
          ? 'Zero-Click Auto-Submit enabled: new qualifying jobs will submit automatically on open company forms.'
          : 'Zero-Click Auto-Submit paused.',
        'ok',
      );
      onUpdated();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Could not update autopilot setting', 'err');
    } finally {
      setBusy(false);
    }
  }

  const speedOptions = [
    { label: 'Live (30s)', sec: 30 },
    { label: 'Fast (1 min)', sec: 60 },
    { label: 'Auto (2 min)', sec: 120 },
    { label: 'Quiet (15 min)', sec: 900 },
  ];

  return (
    <dialog ref={dialogRef} className="modal-dialog" aria-labelledby="live-bridge-title">
      <div className="dialog-head">
        <div>
          <span className="eyebrow">Real-Time Arrival System</span>
          <h1 id="live-bridge-title" style={{ margin: '0.2rem 0 0', fontSize: '1.35rem' }}>
            Instant Job Delivery &amp; Live Alerts
          </h1>
          <p className="hint" style={{ margin: '0.2rem 0 0' }}>
            Stream incoming openings the moment they appear via automatic feed watching, Gmail alerts, or one-click browser capture.
          </p>
        </div>
        <button type="button" onClick={() => dialogRef.current?.close()} aria-label="Close live bridge modal" autoFocus>
          <X size={16} aria-hidden="true" />
          Close
        </button>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
        <div className="panel-card" style={{ padding: '0.95rem', borderColor: policy?.auto_apply_enabled ? 'var(--emerald)' : undefined }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '0.75rem' }}>
            <div style={{ maxInlineSize: '54ch' }}>
              <strong>Zero-Click Live Auto-Apply</strong>
              <div className="hint" style={{ marginTop: '0.2rem' }}>
                Automatically fills and submits new qualifying jobs as soon as they arrive so company portals send confirmation emails straight to your inbox. Pages with CAPTCHA or sign-in pause cleanly with your details ready.
              </div>
            </div>
            <button
              type="button"
              className={policy?.auto_apply_enabled ? 'primary' : undefined}
              disabled={busy}
              onClick={() => void toggleAutopilotSubmit()}
            >
              <Zap size={14} aria-hidden="true" />
              {policy?.auto_apply_enabled ? 'Auto-Apply: ON (Live Submit)' : 'Enable Auto-Apply'}
            </button>
          </div>
        </div>

        <div className="panel-card" style={{ padding: '0.95rem' }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '0.75rem' }}>
            <div>
              <strong>Background Watch Speed</strong>
              <div className="hint">
                Live Stream: {sseConnected ? 'Connected' : 'Connecting…'} &middot; Current interval: {policy?.poll_interval_seconds ?? 900}s
              </div>
            </div>
            <button
              type="button"
              className={desktopAlerts ? 'primary' : undefined}
              onClick={onToggleDesktopAlerts}
            >
              <Bell size={14} aria-hidden="true" />
              {desktopAlerts ? 'Desktop Alerts On' : 'Enable Desktop Alerts'}
            </button>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.45rem', marginTop: '0.75rem' }}>
            {speedOptions.map((opt) => (
              <button
                key={opt.sec}
                type="button"
                className={policy?.poll_interval_seconds === opt.sec ? 'primary' : undefined}
                disabled={busy}
                onClick={() => void setWatchSpeed(opt.sec)}
              >
                <Zap size={13} aria-hidden="true" />
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <form className="panel-card" style={{ padding: '0.95rem' }} onSubmit={handleQuickAlertPush}>
          <div className="field">
            <label htmlFor="instant-alert-paste">
              Instant Paste (Email Alert, WhatsApp, Telegram, LinkedIn/Naukri Message + Link)
            </label>
            <textarea
              id="instant-alert-paste"
              rows={3}
              placeholder="e.g., Freshworks is hiring Software Engineer in Bengaluru (14 LPA) — Skills: Java, Spring Boot, Python, React. Apply: https://boards.greenhouse.io/..."
              value={rawAlertText}
              onChange={(e) => setRawAlertText(e.target.value)}
              required
            />
          </div>
          <div style={{ marginTop: '0.6rem', display: 'flex', justifyContent: 'flex-end' }}>
            <button type="submit" className="primary" disabled={busy}>
              <Send size={14} aria-hidden="true" />
              {busy ? 'Delivering…' : 'Deliver to Platform Now'}
            </button>
          </div>
        </form>

        <div className="grid-2">
          <div className="panel-card" style={{ padding: '0.95rem' }}>
            <strong>Gmail Auto-Forwarder (LinkedIn, Naukri, Foundit)</strong>
            <p className="hint" style={{ margin: '0.3rem 0 0.6rem' }}>
              Run this Google Apps Script on a 1-minute trigger so email job alerts reach JobPulse automatically from your inbox.
            </p>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.45rem' }}>
              <button type="button" onClick={() => void copyText(webhookUrl, 'Webhook URL')}>
                <Copy size={13} aria-hidden="true" />
                Copy Push URL
              </button>
              <button type="button" onClick={() => void copyText(appsScriptCode, 'Gmail Apps Script')}>
                <Copy size={13} aria-hidden="true" />
                Copy Gmail Script
              </button>
            </div>
          </div>

          <div className="panel-card" style={{ padding: '0.95rem' }}>
            <strong>1-Click Browser Clipper Bookmarklet</strong>
            <p className="hint" style={{ margin: '0.3rem 0 0.6rem' }}>
              Save this bookmark button to send any open job tab on LinkedIn, Naukri, or company career sites directly into JobPulse in 1 click.
            </p>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.45rem', alignItems: 'center' }}>
              <a href={bookmarkletHref} className="btn-link" onClick={(e) => e.preventDefault()}>
                ⚡ Send to JobPulse (Drag to Bookmarks)
              </a>
              <button type="button" onClick={() => void copyText(bookmarkletHref, 'Bookmarklet code')}>
                <Copy size={13} aria-hidden="true" />
                Copy Code
              </button>
            </div>
          </div>
        </div>
      </div>
    </dialog>
  );
}
