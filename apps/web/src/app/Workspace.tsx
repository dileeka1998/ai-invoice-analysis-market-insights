import { useState } from 'react';
import type { User } from '../features/auth/api/session';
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
  const [leaving, setLeaving] = useState(false);
  const [error, setError] = useState('');

  async function leave() {
    setLeaving(true);
    setError('');
    try {
      await onSignOut();
    } catch {
      setError('Unable to sign out. Try again.');
      setLeaving(false);
    }
  }

  return <div className="workspace">
    <aside className="sidebar">
      <Brand />
      <nav className="workspace-nav" aria-label="Workspace">
        <button type="button" className="nav-item" aria-current={view === 'invoices' ? 'page' : undefined}
          onClick={() => setView('invoices')}>Invoices</button>
        <button type="button" className="nav-item" aria-current={view === 'uploads' ? 'page' : undefined}
          onClick={() => setView('uploads')}>Uploads</button>
      </nav>
      <section className="user" aria-label="Signed-in user">
        <strong>{user.name}</strong>
        <span>{user.email}</span>
        {error && <p className="error" role="alert">{error}</p>}
        <button type="button" onClick={leave} disabled={leaving}>{leaving ? 'Signing out…' : 'Sign out'}</button>
      </section>
    </aside>
    {view === 'invoices' ? <InvoiceWorkspace onSessionExpired={onSessionExpired} />
      : <UploadWorkspace onSessionExpired={onSessionExpired} />}
  </div>;
}
