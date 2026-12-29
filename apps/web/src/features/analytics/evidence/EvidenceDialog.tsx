import { createContext, lazy, Suspense, useContext, useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { ApiError } from '../../../shared/api/client';
import { getInvoice } from '../../invoices/api/invoices';
import { formatAmount, formatDate } from '../../invoices/utils/format';
import { DetailIcon } from '../../jobs/components/DetailIcon';
import type { Contribution } from '../api/dashboard';
import { resolveContributor } from './evidence';
import type { Contributor, Evidence } from './evidence';
import './evidence.css';

const SourcePreview = lazy(() => import('./SourcePreview'));
const OpenEvidence = createContext<((selection: Evidence) => void) | null>(null);
const pageSize = 5;

export function useEvidence() {
  const open = useContext(OpenEvidence);
  if (!open) throw new Error('Reports require the analytics evidence provider.');
  return open;
}

interface Handlers {
  onSessionExpired: () => void;
  onRefresh: () => void;
}

export function EvidenceProvider({ children, ...handlers }: Handlers & { children: ReactNode }) {
  const [selection, setSelection] = useState<Evidence>();
  return <OpenEvidence.Provider value={setSelection}>
    {children}
    {selection && <EvidenceDialog selection={selection} onClose={() => setSelection(undefined)} {...handlers} />}
  </OpenEvidence.Provider>;
}

function InvoiceEntry({ source, onOpen, onSessionExpired, onRefresh }: Handlers & {
  source: Contribution; onOpen: (entry: Contributor) => void;
}) {
  const [entry, setEntry] = useState<Contributor>();
  const [error, setError] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    getInvoice(source.id, signal).then(invoice => {
      if (signal.aborted) return;
      const match = resolveContributor(source, invoice);
      if (!match) setError('The verified invoice or line item has changed.');
      else setEntry(match);
    }).catch(failure => {
      if (signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else setError('This verified invoice is no longer available or could not be loaded.');
    });
    return () => controller.abort();
  }, [source, onSessionExpired]);
  if (error) return <li role="alert">{error}<button className="secondary" type="button" onClick={onRefresh}>Refresh analytics</button></li>;
  if (!entry) return <li role="status">Checking invoice revision…</li>;
  const { invoice, row } = entry;
  return <li>
    <div className="evidence-record">
      <strong>{invoice.number || invoice.filename}</strong>
      <span>{invoice.supplier ?? 'Unknown supplier'} · {formatDate(invoice.issuedOn)}</span>
      <small>{invoice.number && invoice.filename + ' · '}Verified revision {invoice.revision}</small>
      {row && <span className="evidence-row">Line item ID {row.id} · {row.description}</span>}
    </div>
    <div className="evidence-amount">
      <small>{row ? (row.unit ? 'Unit price per ' + row.unit : 'Unit price') : 'Invoice total'}</small>
      <strong>{row ? formatAmount(row.unitPrice, row.currency) : formatAmount(invoice.amount, invoice.currency)}</strong>
    </div>
    <button className="secondary" type="button" onClick={() => onOpen(entry)}>
      <DetailIcon name="file" />View source
    </button>
  </li>;
}

function EvidenceDialog({ selection, onClose, ...handlers }: Handlers & {
  selection: Evidence; onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [page, setPage] = useState(0);
  const [source, setSource] = useState<Contributor>();
  const start = page * pageSize;
  const total = selection.sources.length;
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
    dialog.current?.scrollTo(0, 0);
  }, [page, source]);

  return <dialog className="evidence-dialog" ref={dialog} aria-labelledby="evidence-heading" data-preview={!!source}
    onCancel={event => { event.preventDefault(); if (source) setSource(undefined); else onClose(); }}>
    <header>
      <div>
        <small>{selection.measure}</small>
        <h2 id="evidence-heading" tabIndex={-1} ref={heading}>{source ? source.invoice.filename : 'Contributing invoices'}</h2>
      </div>
      <button type="button" className="secondary" onClick={onClose}>Close</button>
    </header>
    <div className="evidence-summary">
      <span>{selection.label}</span><strong>{selection.value}</strong>
    </div>
    {source ? <>
      <button type="button" className="evidence-back" onClick={() => setSource(undefined)}>
        <DetailIcon name="back" />Back to contributing invoices
      </button>
      <Suspense fallback={<p role="status">Loading preview…</p>}>
        <SourcePreview entry={source} field={selection.field} {...handlers} />
      </Suspense>
    </> : <>
      <div className="evidence-pager">
        <span>{total > pageSize ? (start + 1) + '–' + Math.min(start + pageSize, total) + ' of ' : ''}
          {total} {total === 1 ? 'invoice' : 'invoices'}</span>
        {total > pageSize && <>
          <button type="button" className="secondary" disabled={!page} onClick={() => setPage(page - 1)}>Previous</button>
          <button type="button" className="secondary" disabled={start + pageSize >= total} onClick={() => setPage(page + 1)}>Next</button>
        </>}
      </div>
      <ul className="evidence-list" key={page}>
        {selection.sources.slice(start, start + pageSize).map(item =>
          <InvoiceEntry key={item.id} source={item} onOpen={setSource} {...handlers} />)}
      </ul>
    </>}
  </dialog>;
}
