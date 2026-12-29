import { useEffect, useState } from 'react';
import { ApiError } from '../../../shared/api/client';
import { PRODUCT_NAME } from '../../../shared/ui/Brand';
import { DetailIcon } from '../../jobs/components/DetailIcon';
import { getDashboard, initialFilters } from '../api/dashboard';
import type { Dashboard, DashboardFilters } from '../api/dashboard';
import { DashboardReports } from './DashboardReports';
import { EvidenceProvider } from '../evidence/EvidenceDialog';
import { defaultLayout } from '../canvas/layout';
import { snapshotSeries, type SavedWorkspace } from '../api/workspaces';
import { savedTime, WorkspaceActions } from './WorkspaceActions';
import './analytics.css';
import { MarketWorkspace } from '../market/MarketWorkspace';

function choices(values: string[] = [], current: string) {
  return (current && !values.includes(current) ? [current, ...values] : values)
    .map(value => <option key={value}>{value}</option>);
}

export function AnalyticsWorkspace({ onSessionExpired }: { onSessionExpired: () => void }) {
  const [filters, setFilters] = useState(initialFilters);
  const [market, setMarket] = useState(false);
  const [table, setTable] = useState(false);
  const [series, setSeries] = useState('');
  const [layout, setLayout] = useState(defaultLayout);
  const [data, setData] = useState<Dashboard>();
  const [saved, setSaved] = useState<SavedWorkspace>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const invalid = Boolean(filters.from && filters.to && filters.from > filters.to);

  useEffect(() => {
    document.title = (market ? 'Market insights' : 'Analytics') + ' | ' + PRODUCT_NAME;
  }, [market]);

  useEffect(() => {
    if (invalid || saved) return;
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
  }, [filters, invalid, saved, onSessionExpired]);

  function restore(item: SavedWorkspace) {
    const snapshot = item.snapshot;
    setSaved(item);
    setFilters({ ...initialFilters, ...snapshot.filters });
    setSeries(snapshot.series);
    setTable(snapshot.table);
    setLayout(snapshot.layout);
    setData(snapshot.data);
    setError('');
    setLoading(false);
  }

  function change(update: Partial<DashboardFilters>) {
    setSaved(undefined);
    setError('');
    setLoading(true);
    setFilters(current => ({ ...current, ...update }));
  }

  if (market) return <MarketWorkspace onBack={() => setMarket(false)} onSessionExpired={onSessionExpired} />;

  return <main className="workspace-page analytics-workspace">
    <header>
      <div><h1>Analytics</h1><p>{saved ? 'Saved analysis' : 'Verified invoices by issue date'}</p></div>
      <div className="analytics-actions">
        {!saved && <button type="button" className="secondary" onClick={() => setMarket(true)}>
          <DetailIcon name="activity" />Market insights</button>}
        {!saved && <div role="group" aria-label="Report view">
          <button type="button" aria-pressed={!table} onClick={() => setTable(false)}>
            <DetailIcon name="compare" />Charts</button>
          <button type="button" aria-pressed={table} onClick={() => setTable(true)}>
            <DetailIcon name="list" />Tables</button>
        </div>}
        {!saved && <button type="button" className="secondary" onClick={() => change({})} disabled={loading || invalid}>
          <DetailIcon name="refresh" />Refresh</button>}
        <WorkspaceActions settings={{ layout, series: snapshotSeries(layout, series, data?.prices), table, filters }}
          current={saved} version={!loading && !error && !invalid ? data?.version : undefined}
          onOpen={restore} onSessionExpired={onSessionExpired} />
      </div>
    </header>
    {saved ? <section className="workspace-panel saved-context">
      <div>
        <small>Snapshot · {savedTime(saved)} · {table ? 'Tables' : 'Charts'}</small>
        <h2>{saved.name}</h2>
        <p>{filters.supplier || 'All suppliers'} · {filters.currency || 'All currencies'} · {filters.from || filters.to
          ? [filters.from && 'From ' + filters.from, filters.to && 'through ' + filters.to].filter(Boolean).join(' ')
          : 'All issue dates'}</p>
        <p>Values are fixed at save time. Use live data to edit this view or save a new copy.</p>
      </div>
      <button type="button" className="secondary" onClick={() => change({})}>
        <DetailIcon name="refresh" />Use live data
      </button>
    </section> : <div className="workspace-panel analytics-filters" role="group" aria-label="Report filters">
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
    </div>}
    {invalid || error ? <p className="error" role="alert">
      {invalid ? 'Choose an end date on or after the start date.' : error}
    </p> : loading ? <p role="status">Loading verified invoices…</p> : data &&
      <EvidenceProvider onSessionExpired={onSessionExpired} onRefresh={() => change({})}>
        <DashboardReports data={data} table={table} layout={layout} onLayout={setLayout} saved={!!saved}
          onSupplier={supplier => change({ supplier })}
          selected={series} setSelected={setSeries} />
      </EvidenceProvider>}
  </main>;
}
