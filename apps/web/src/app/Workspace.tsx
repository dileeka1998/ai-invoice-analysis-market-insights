import { useState } from 'react';
import type { User } from '../features/auth/api/session';
import type { UploadDetail } from '../features/jobs/api/jobs';
import type { Invoice } from '../features/invoices/api/invoices';
import { InvoiceWorkspace } from '../features/invoices/components/InvoiceWorkspace';
import { AnalyticsWorkspace } from '../features/analytics/components/AnalyticsWorkspace';
import { UploadWorkspace } from '../features/jobs/components/UploadWorkspace';
import { Brand } from '../shared/ui/Brand';
import './workspace.css';

interface WorkspaceProps {
  user: User;
  onSignOut: () => Promise<void>;
  onSessionExpired: () => void;
}

export function Workspace({ user, onSignOut, onSessionExpired }: WorkspaceProps) {
  const [view, setView] = useState<'invoices' | 'uploads' | 'analytics'>('invoices');
  const [reviewDirty, setReviewDirty] = useState(false);
  const [detail, setDetail] = useState<UploadDetail>();
  const [source, setSource] = useState<Invoice>();
  const [sidebarExpanded, setSidebarExpanded] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const [error, setError] = useState('');
  const showingDetail = Boolean(detail || source);
  const sidebarCollapsed = showingDetail && !sidebarExpanded;

  function openDetail(next?: UploadDetail) {
    setSource(undefined);
    setDetail(next);
    setSidebarExpanded(false);
  }

  function canLeaveReview() {
    return !reviewDirty || window.confirm('Leave this review and discard unsaved changes?');
  }

  async function leave() {
    if (!canLeaveReview()) return;
    setLeaving(true);
    setError('');
    try {
      await onSignOut();
    } catch {
      setError('Unable to sign out. Try again.');
      setLeaving(false);
    }
  }

  return <div className="workspace" data-review={showingDetail} data-sidebar-collapsed={sidebarCollapsed}>
    <aside className="sidebar">
      {showingDetail && <button type="button" className="sidebar-toggle" aria-label="Workspace sidebar"
        aria-expanded={sidebarExpanded} aria-controls="workspace-sidebar-content"
        title={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        onClick={() => setSidebarExpanded(expanded => !expanded)}>
        <span className="sidebar-toggle-icon" aria-hidden="true" />
        <span className="sidebar-toggle-label" aria-hidden="true">Workspace</span>
      </button>}
      <div id="workspace-sidebar-content" className="sidebar-content" hidden={sidebarCollapsed}>
        <Brand />
        <nav className="workspace-nav" aria-label="Workspace">
          <button type="button" className="nav-item" aria-current={view === 'invoices' ? 'page' : undefined}
            onClick={() => {
              if (!canLeaveReview()) return;
              openDetail();
              setView('invoices');
            }}>Invoices</button>
          <button type="button" className="nav-item" aria-current={view === 'uploads' ? 'page' : undefined}
            onClick={() => {
              if (!canLeaveReview()) return;
              openDetail();
              setView('uploads');
            }}>Uploads</button>
          <button type="button" className="nav-item" aria-current={view === 'analytics' ? 'page' : undefined}
            onClick={() => {
              if (!canLeaveReview()) return;
              openDetail();
              setView('analytics');
            }}>Analytics</button>
        </nav>
        <section className="user" aria-label="Signed-in user">
          <strong>{user.name}</strong>
          <span>{user.email}</span>
          {error && <p className="error" role="alert">{error}</p>}
          <button type="button" onClick={leave} disabled={leaving}>{leaving ? 'Signing out…' : 'Sign out'}</button>
        </section>
      </div>
    </aside>
    {view === 'invoices' ? <InvoiceWorkspace onSessionExpired={onSessionExpired} source={source}
      onReviewDirty={setReviewDirty} onSource={invoice => { setSource(invoice); setSidebarExpanded(false); }} />
      : view === 'analytics' ? <AnalyticsWorkspace onSessionExpired={onSessionExpired} />
      : <UploadWorkspace onSessionExpired={onSessionExpired} onReviewDirty={setReviewDirty}
        detail={detail} onDetailChange={openDetail} />}
  </div>;
}
