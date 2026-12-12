import { useState } from 'react';
import type { User } from '../features/auth/api/session';
import type { UploadJob } from '../features/jobs/api/jobs';
import { InvoiceWorkspace } from '../features/invoices/components/InvoiceWorkspace';
import { UploadWorkspace } from '../features/jobs/components/UploadWorkspace';
import { Brand } from '../shared/ui/Brand';
import './workspace.css';

interface WorkspaceProps {
  user: User;
  onSignOut: () => Promise<void>;
  onSessionExpired: () => void;
}

export function Workspace({ user, onSignOut, onSessionExpired }: WorkspaceProps) {
  const [view, setView] = useState<'invoices' | 'uploads'>('invoices');
  const [reviewDirty, setReviewDirty] = useState(false);
  const [reviewJob, setReviewJob] = useState<UploadJob>();
  const [reviewSidebarExpanded, setReviewSidebarExpanded] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const [error, setError] = useState('');
  const reviewing = view === 'uploads' && Boolean(reviewJob);
  const sidebarCollapsed = reviewing && !reviewSidebarExpanded;

  function openReview(job?: UploadJob) {
    setReviewJob(job);
    setReviewSidebarExpanded(false);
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

  return <div className="workspace" data-review={reviewing} data-sidebar-collapsed={sidebarCollapsed}>
    <aside className="sidebar">
      {reviewing && <button type="button" className="sidebar-toggle" aria-label="Workspace sidebar"
        aria-expanded={reviewSidebarExpanded} aria-controls="workspace-sidebar-content"
        title={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        onClick={() => setReviewSidebarExpanded(expanded => !expanded)}>
        <span className="sidebar-toggle-icon" aria-hidden="true" />
        <span className="sidebar-toggle-label" aria-hidden="true">Workspace</span>
      </button>}
      <div id="workspace-sidebar-content" className="sidebar-content" hidden={sidebarCollapsed}>
        <Brand />
        <nav className="workspace-nav" aria-label="Workspace">
          <button type="button" className="nav-item" aria-current={view === 'invoices' ? 'page' : undefined}
            onClick={() => {
              if (!canLeaveReview()) return;
              openReview();
              setView('invoices');
            }}>Invoices</button>
          <button type="button" className="nav-item" aria-current={view === 'uploads' ? 'page' : undefined}
            onClick={() => {
              if (!canLeaveReview()) return;
              openReview();
              setView('uploads');
            }}>Uploads</button>
        </nav>
        <section className="user" aria-label="Signed-in user">
          <strong>{user.name}</strong>
          <span>{user.email}</span>
          {error && <p className="error" role="alert">{error}</p>}
          <button type="button" onClick={leave} disabled={leaving}>{leaving ? 'Signing out…' : 'Sign out'}</button>
        </section>
      </div>
    </aside>
    {view === 'invoices' ? <InvoiceWorkspace onSessionExpired={onSessionExpired} />
      : <UploadWorkspace onSessionExpired={onSessionExpired} onReviewDirty={setReviewDirty}
        reviewJob={reviewJob} onReviewChange={openReview} />}
  </div>;
}
