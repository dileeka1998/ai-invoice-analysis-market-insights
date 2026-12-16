import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { ApiError } from '../../../shared/api/client';
import { PRODUCT_NAME } from '../../../shared/ui/Brand';
import { BannerWaves } from '../../../shared/ui/BannerWaves';
import { DetailIcon } from '../../jobs/components/DetailIcon';
import { defaultFilters, getInvoices } from '../api/invoices';
import type { Filters, Invoice, InvoicePage, SupplierTotal } from '../api/invoices';
import { InvoiceTable, SupplierTable } from './InvoiceTable';
import './invoices.css';

const Review = lazy(() => import('../../review/components/InvoiceReviewWorkspace'));

interface InvoiceWorkspaceProps {
  onSessionExpired: () => void;
  source?: Invoice;
  onReviewDirty: (dirty: boolean) => void;
  onSource: (invoice?: Invoice) => void;
}

function options(values: string[], current: string) {
  return (current && !values.includes(current) ? [current, ...values] : values).map(value => <option key={value}>{value}</option>);
}

export function InvoiceWorkspace({ onSessionExpired, source, onReviewDirty, onSource }: InvoiceWorkspaceProps) {
  const [filters, setFilters] = useState(defaultFilters);
  const [summary, setSummary] = useState(false);
  const [previous, setPrevious] = useState<Filters>();
  const [data, setData] = useState<InvoicePage>();
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');
  const heading = useRef<HTMLHeadingElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const scroll = useRef(0);

  useEffect(() => {
    if (source) { window.scrollTo(0, 0); return; }
    document.title = `Invoices | ${PRODUCT_NAME}`;
    heading.current?.focus({ preventScroll: true });
  }, [source]);

  useEffect(() => {
    if (source) { setBusy(true); return; }
    const abort = new AbortController();
    setError('');
    setBusy(true);
    const timer = window.setTimeout(() => {
      getInvoices(filters, abort.signal).then(result => {
        if (!abort.signal.aborted) setData(result);
      }).catch(failure => {
        if (abort.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
        else setError(failure instanceof ApiError ? failure.message : 'Unable to load verified invoices. Try refreshing.');
      }).finally(() => { if (!abort.signal.aborted) setBusy(false); });
    }, filters.search ? 220 : 0);
    return () => { abort.abort(); window.clearTimeout(timer); };
  }, [source, filters, revision, onSessionExpired]);

  useEffect(() => {
    if (!busy && !source && scroll.current) {
      window.scrollTo(0, scroll.current);
      scroll.current = 0;
    }
  }, [busy, source]);

  function change(next: Partial<Filters>) {
    setBusy(true);
    setFilters(current => ({ ...current, page: 1, ...next }));
  }

  function showSummary() {
    setSummary(true);
    change(previous ?? { eligibility: '' });
    setPrevious(undefined);
  }

  function drill(group: SupplierTotal) {
    setPrevious(filters);
    setSummary(false);
    change({ supplier: group.supplier, eligibility: 'included', currency: group.currency });
    panel.current?.scrollIntoView({ block: 'start' });
  }

  if (source) return <Suspense fallback={<p role="status">Loading invoice source…</p>}>
    <Review job={source} backLabel="Back to invoices" onDirtyChange={onReviewDirty}
      onSessionExpired={onSessionExpired} onClose={() => { setBusy(true); onSource(); }} />
  </Suspense>;

  const result = !busy && !error ? data : undefined;
  const count = summary ? result?.groups.length ?? 0 : result?.total ?? 0;
  const pages = Math.max(1, Math.ceil(count / filters.pageSize));
  const page = summary ? Math.min(pages, filters.page) : result?.page ?? 1;
  const start = (page - 1) * filters.pageSize;
  const filtered = Boolean(filters.search || filters.supplier || filters.currency || filters.eligibility || filters.from || filters.to);

  return <main className="workspace-page invoice-register">
    <header>
      <h1 ref={heading} tabIndex={-1}>Invoices</h1>
      <button type="button" className="secondary" disabled={busy} onClick={() => setRevision(value => value + 1)}>
        <DetailIcon name="refresh" />Refresh</button>
    </header>
    <section className="workspace-banner" aria-label="Verified invoice summary">
      <BannerWaves />
      <dl>
        <div><dt><DetailIcon name="check" />Verified invoices</dt><dd>{result?.total ?? '—'}</dd></div>
        <div><dt><DetailIcon name="compare" />Included in totals</dt><dd>{result?.included ?? '—'}</dd></div>
        <div><dt><DetailIcon name="alert" />Excluded from totals</dt><dd>{result ? result.total - result.included : '—'}</dd></div>
      </dl>
      <p>Totals require a supplier, a clear issue date, a gross total and a resolved currency. Each currency is shown separately.</p>
    </section>
    <div className="workspace-panel register-panel" ref={panel}>
      <div className="register-tabs" role="group" aria-label="Invoice views">
        <button type="button" aria-pressed={!summary} onClick={() => { if (summary) { setSummary(false); change({}); } }}>
          <DetailIcon name="file" />Invoice list</button>
        <button type="button" aria-pressed={summary} onClick={() => { if (!summary) { setPrevious(undefined); setSummary(true); change({ eligibility: '' }); } }}>
          <DetailIcon name="vendor" />Supplier totals</button>
      </div>
      <div className="register-filters" role="group" aria-label="Filter verified invoices">
        <label>Search
          <input type="search" placeholder="Invoice, file or supplier" value={filters.search} maxLength={200}
            onChange={e => change({ search: e.target.value })} />
        </label>
        <label>Supplier
          <select value={filters.supplier} onChange={e => change({ supplier: e.target.value })}>
            <option value="">All suppliers</option>{options(data?.suppliers ?? [], filters.supplier)}
          </select>
        </label>
        <label>Currency
          <select value={filters.currency} onChange={e => change({ currency: e.target.value })}>
            <option value="">All</option>{options(data?.currencies ?? [], filters.currency)}
          </select>
        </label>
        <label>Issued from<input type="date" value={filters.from} onChange={e => change({ from: e.target.value })} /></label>
        <label>Issued through<input type="date" value={filters.to} onChange={e => change({ to: e.target.value })} /></label>
        {!summary && <label>Supplier totals
          <select value={filters.eligibility} onChange={e => change({ eligibility: e.target.value })}>
            <option value="">All invoices</option><option value="included">Included</option><option value="excluded">Excluded</option>
          </select>
        </label>}
        <button className="record-link" type="button" disabled={!filtered}
          onClick={() => { setPrevious(undefined); change({ ...defaultFilters, pageSize: filters.pageSize }); }}>Clear filters</button>
      </div>
      {previous && <button type="button" className="record-link return-summary" onClick={showSummary}>
        <DetailIcon name="back" />Back to supplier totals</button>}
      {error && <p className="error" role="alert">{error}</p>}
      {busy && <p className="register-empty" role="status">Loading verified invoices…</p>}
      {result && (count === 0 ? <p className="register-empty" role="status">
        {result.total ? 'No invoices in this selection qualify for supplier totals. Check the excluded fields in Invoices.'
          : filtered ? 'No verified invoices match these filters.' : 'Verify an invoice in Uploads to see it here.'}
      </p> : <>
        {summary
          ? <SupplierTable groups={result.groups.slice(start, start + filters.pageSize)} onSelect={drill} />
          : <InvoiceTable items={result.items} onSessionExpired={onSessionExpired}
              onSource={invoice => { scroll.current = window.scrollY; onSource(invoice); }} />}
        <nav className="register-pager" aria-label="Invoice pages">
          <span role="status">{start + 1}–{Math.min(count, start + filters.pageSize)} of {count}</span>
          <label>Per page <select value={filters.pageSize} onChange={e => change({ pageSize: Number(e.target.value) })}>
            {[5, 10, 25, 50].map(size => <option key={size}>{size}</option>)}
          </select></label>
          <button type="button" className="secondary" disabled={page <= 1} onClick={() => change({ page: page - 1 })}>Previous</button>
          <span>Page {page} of {pages}</span>
          <button type="button" className="secondary" disabled={page >= pages} onClick={() => change({ page: page + 1 })}>Next</button>
        </nav>
      </>)}
    </div>
  </main>;
}
