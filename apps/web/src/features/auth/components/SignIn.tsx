import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { ApiError } from '../../../shared/api/client';
import { Brand, PRODUCT_NAME } from '../../../shared/ui/Brand';
import { signIn } from '../api/session';
import type { User } from '../api/session';
import './sign-in.css';

interface SignInProps {
  onSignIn: (user: User) => void;
  focusHeading: boolean;
}

export function SignIn({ onSignIn, focusHeading }: SignInProps) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const title = useRef<HTMLHeadingElement>(null);
  const errorSummary = useRef<HTMLParagraphElement>(null);

  useEffect(() => {
    document.title = `Sign in | ${PRODUCT_NAME}`;
    if (focusHeading) title.current?.focus();
  }, [focusHeading]);

  useEffect(() => {
    if (error) errorSummary.current?.focus();
  }, [error]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    const email = String(form.get('email') ?? '');
    const password = String(form.get('password') ?? '');
    setBusy(true);
    setError('');
    try {
      onSignIn(await signIn(email, password));
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : 'Unable to sign in. Try again.');
    } finally {
      setBusy(false);
    }
  }

  return <main className="sign-in">
    <section className="welcome">
      <Brand />
      <div>
        <h1>AI Invoice Analysis<br />&amp; Market Insights</h1>
        <p>Upload invoices and review your suppliers and totals.</p>
      </div>
    </section>
    <section className="sign-in-form" aria-labelledby="sign-in-title">
      <form method="post" onSubmit={submit} aria-busy={busy}>
        <h2 id="sign-in-title" ref={title} tabIndex={-1}>Sign in</h2>
        <label>
          Email address
          <input name="email" type="email" autoComplete="username" autoCorrect="off" autoCapitalize="none"
            spellCheck={false} enterKeyHint="next" maxLength={254} required />
        </label>
        <label>
          Password
          <input name="password" type="password" autoComplete="current-password" enterKeyHint="go"
            maxLength={256} required />
        </label>
        {error && <p ref={errorSummary} tabIndex={-1} className="error" role="alert">{error}</p>}
        <button type="submit" className="primary" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
    </section>
  </main>;
}
