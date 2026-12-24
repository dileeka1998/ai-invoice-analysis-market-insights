import { useEffect, useState } from 'react';
import { ApiError } from '../../../shared/api/client';
import { PRODUCT_NAME } from '../../../shared/ui/Brand';
import { DetailIcon } from '../../jobs/components/DetailIcon';
import { getDashboard, initialFilters } from '../api/dashboard';
import type { Dashboard, DashboardFilters } from '../api/dashboard';
import { DashboardReports } from './DashboardReports';
import { EvidenceProvider } from '../evidence/EvidenceDialog';
import { defaultLayout } from '../canvas/layout';
import './analytics.css';

function choices(values: string[] = [], current: string) {
  return (current && !values.includes(current) ? [current, ...values] : values)
    .map(value => <option key={value}>{value}</option>);
}

export function AnalyticsWorkspace({ onSessionExpired }: { onSessionExpired: () => void }) {
  const [filters, setFilters] = useState(initialFilters);
  const [table, setTable] = useState(false);
  const [series, setSeries] = useState('');
  const [layout, setLayout] = useState(defaultLayout);
  const [data, setData] = useState<Dashboard>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const invalid = Boolean(filters.from && filters.to && filters.from > filters.to);

  useEffect(() => {
    document.title = 'Analytics | ' + PRODUCT_NAME;
  }, []);

  useEffect(() => {
    if (invalid) return;
    const controller = new AbortController();
    const { signal } = controller;
    getDashboard(filters, signal).then(result => {
      if (signal.aborted) return;
      setData(result);
      setLoading(false);
    }).catch(failure => {
      if (signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 401) return onSessionExpired();
      setError(failure instanceof ApiError ? failure.message : 'Could not load analytics. Try refreshing.');
      setLoading(false);
    });
    return () => controller.abort();
  }, [filters, invalid, onSessionExpired]);

  function change(update: Partial<DashboardFilters>) {
    setError('');
    setLoading(true);
    setFilters(current => ({ ...current, ...update }));
  }

  return <main className="workspace-page analytics-workspace">
    <header>
      <div><h1>Analytics</h1><p>Verified invoices by issue date</p></div>
      <div className="analytics-actions">
        <div role="group" aria-label="Report view">
          <button type="button" aria-pressed={!table} onClick={() => setTable(false)}>
            <DetailIcon name="compare" />Charts</button>
          <button type="button" aria-pressed={table} onClick={() => setTable(true)}>
            <DetailIcon name="list" />Tables</button>
        </div>
        <button type="button" className="secondary" onClick={() => change({})} disabled={loading || invalid}>
          <DetailIcon name="refresh" />Refresh</button>
      </div>
    </header>
    <div className="workspace-panel analytics-filters" role="group" aria-label="Report filters">
      <label>Supplier
        <select value={filters.supplier} onChange={e => change({ supplier: e.target.value })}>
          <option value="">All suppliers</option>{choices(data?.suppliers, filters.supplier)}
        </select>
      </label>
      <label>Currency
        <select value={filters.currency} onChange={e => change({ currency: e.target.value })}>
          <option value="">All currencies</option>{choices(data?.currencies, filters.currency)}
        </select>
      </label>
      <label>From
        <input type="date" value={filters.from} onChange={e => change({ from: e.target.value })} />
      </label>
      <label>To
        <input type="date" value={filters.to} aria-invalid={invalid} onChange={e => change({ to: e.target.value })} />
      </label>
      <button type="button" className="secondary" onClick={() => { setSeries(''); change(initialFilters); }}>Clear filters</button>
    </div>
    {invalid || error ? <p className="error" role="alert">
      {invalid ? 'Choose an end date on or after the start date.' : error}
    </p> : loading ? <p role="status">Loading verified invoices…</p> : data &&
      <EvidenceProvider onSessionExpired={onSessionExpired} onRefresh={() => change({})}>
        <DashboardReports data={data} table={table} layout={layout} onLayout={setLayout}
          onSupplier={supplier => change({ supplier })}
          selected={series} setSelected={setSeries} />
      </EvidenceProvider>}
  </main>;
}
