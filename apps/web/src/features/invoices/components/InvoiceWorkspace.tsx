import { useEffect, useRef, useState } from 'react';
import type { User } from '../../auth/api/session';
import { ApiError } from '../../../shared/api/client';
import { Brand } from '../../../shared/ui/Brand';
import { getInvoice, getInvoices } from '../api/invoices';
import type { Invoice } from '../api/invoices';
import { formatAmount, formatDate } from '../utils/format';
import { InvoiceTable } from './InvoiceTable';
import './invoices.css';

interface InvoiceWorkspaceProps {
  user: User;
  onSignOut: () => Promise<void>;
  onSessionExpired: () => void;
}

export function InvoiceWorkspace({ user, onSignOut, onSessionExpired }: InvoiceWorkspaceProps) {
  const [invoices, setInvoices] = useState<Invoice[] | null>(null);
  const [error, setError] = useState('');
  const [detail, setDetail] = useState<Invoice | null>(null);
  const [returnFocusId, setReturnFocusId] = useState<string>();
  const [opening, setOpening] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const listHeading = useRef<HTMLHeadingElement>(null);
  const detailHeading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    listHeading.current?.focus();
  }, []);

  useEffect(() => {
    document.title = `${detail ? detail.number : 'Your invoices'} | Invoice Workspace`;
    if (detail) detailHeading.current?.focus();
  }, [detail]);

  useEffect(() => {
    const controller = new AbortController();
    getInvoices(controller.signal).then(setInvoices).catch(failure => {
      if (controller.signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else setError('Unable to load invoices. Refresh the page to try again.');
    });
    return () => controller.abort();
  }, [onSessionExpired]);

  async function open(id: string) {
    if (opening) return;
    setOpening(true);
    setError('');
    try {
      setDetail(await getInvoice(id));
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else setError(failure instanceof ApiError ? failure.message : 'Unable to open this invoice.');
    } finally {
      setOpening(false);
    }
  }

  function backToInvoices() {
    if (detail) setReturnFocusId(detail.id);
    setDetail(null);
    setError('');
  }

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
      <button type="button" className="nav-item" onClick={backToInvoices} disabled={opening}>Invoices</button>
      <section className="user" aria-label="Signed-in user">
        <strong>{user.name}</strong>
        <span>{user.email}</span>
        <button type="button" onClick={leave} disabled={leaving}>{leaving ? 'Signing out…' : 'Sign out'}</button>
      </section>
    </aside>
    <main className="content">
      {error && <p className="error" role="alert">{error}</p>}
      {detail ? <>
        <button type="button" className="back" onClick={backToInvoices}>← Back to invoices</button>
        <h1 ref={detailHeading} tabIndex={-1}>{detail.number}</h1>
        <dl className="invoice-detail">
          <div><dt>Supplier</dt><dd>{detail.supplier}</dd></div>
          <div><dt>Issued</dt><dd>{formatDate(detail.issuedOn)}</dd></div>
          <div><dt>Total</dt><dd>{formatAmount(detail)}</dd></div>
        </dl>
      </> : <>
        <h1 ref={listHeading} tabIndex={-1}>Your invoices</h1>
        {invoices === null && !error && <p role="status">Loading invoices…</p>}
        {invoices?.length === 0 && <p>No invoices yet.</p>}
        {invoices && invoices.length > 0 && <>
          <dl className="summary">
            <div><dt>Invoices</dt><dd>{invoices.length}</dd></div>
            <div><dt>Suppliers</dt><dd>{new Set(invoices.map(invoice => invoice.supplier)).size}</dd></div>
            <div><dt>Latest invoice</dt><dd>{formatDate(invoices[0].issuedOn)}</dd></div>
          </dl>
          <InvoiceTable invoices={invoices} opening={opening} returnFocusId={returnFocusId} onOpen={open} />
        </>}
      </>}
    </main>
  </div>;
}
