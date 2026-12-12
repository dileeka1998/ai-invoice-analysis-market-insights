import { useCallback, useEffect, useState } from 'react';
import { getSession, signOut } from '../features/auth/api/session';
import type { User } from '../features/auth/api/session';
import { SignIn } from '../features/auth/components/SignIn';
import { InvoiceWorkspace } from '../features/invoices/components/InvoiceWorkspace';
import { ApiError } from '../shared/api/client';
import { Brand } from '../shared/ui/Brand';

export function App() {
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [restoreSignInFocus, setRestoreSignInFocus] = useState(false);

  const clearUser = useCallback(() => {
    setRestoreSignInFocus(true);
    setUser(null);
  }, []);

  async function leave() {
    await signOut();
    clearUser();
  }

  useEffect(() => {
    const controller = new AbortController();
    getSession(controller.signal).then(setUser).catch(failure => {
      if (controller.signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 401) setUser(null);
      else setError(true);
    });
    return () => controller.abort();
  }, [attempt]);

  if (error) return <main className="gate"><Brand /><p role="alert">Unable to connect to the workspace.</p>
    <button type="button" className="primary" onClick={() => { setError(false); setAttempt(value => value + 1); }}>
      Try again
    </button>
  </main>;
  if (user === undefined) return <main className="gate"><Brand /><p role="status">Loading workspace…</p></main>;
  return user
    ? <InvoiceWorkspace key={user.email} user={user} onSignOut={leave} onSessionExpired={clearUser} />
    : <SignIn onSignIn={setUser} focusHeading={restoreSignInFocus} />;
}
