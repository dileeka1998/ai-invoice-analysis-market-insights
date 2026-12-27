import { BannerWaves } from '../../../shared/ui/BannerWaves';
import { DetailIcon } from '../../jobs/components/DetailIcon';
import { formatAmount, formatDate } from '../../invoices/utils/format';
import { seriesKey, type Dashboard, type Exclusions, type Price } from '../api/dashboard';
import { ReportChart } from './ReportChart';
import { CanvasControls } from '../canvas/CanvasControls';
import type { CanvasSettings } from '../canvas/CanvasControls';
import { ReportCanvas } from '../canvas/ReportCanvas';
import { panelNames } from '../canvas/layout';
import { useEvidence } from '../evidence/EvidenceDialog';

const monthFormat = new Intl.DateTimeFormat('en-GB', { month: 'short', year: 'numeric', timeZone: 'UTC' });
const monthLabel = (month: string) => monthFormat.format(new Date(month + '-01T00:00:00Z'));

function Coverage({ excluded, name }: { excluded: Exclusions; name: string }) {
  if (!excluded.count) return null;
  return <details className="report-coverage">
    <summary>{name} exclusions ({excluded.count})</summary>
    <p>Missing or unresolved fields can overlap.</p>
    <ul>{Object.entries(excluded.reasons).map(([issue, count]) =>
      <li key={issue}>{issue} <strong>{count}</strong></li>)}</ul>
  </details>;
}

interface SeriesSelection {
  saved: boolean;
  selected: string;
  setSelected: (key: string) => void;
}

type PricePanelProps = SeriesSelection & { prices: Price[]; excluded: Exclusions; table: boolean };

function PricePanel({ prices, excluded, table, selected, setSelected, saved }: PricePanelProps) {
  const groups = new Map<string, Price[]>();
  for (const price of prices) {
    const key = seriesKey(price);
    const entries = groups.get(key) ?? [];
    entries.push(price);
    groups.set(key, entries);
  }
  const key = selected || (groups.keys().next().value ?? '');
  const series = groups.get(key) ?? [];
  return <section className="workspace-panel report-card">
    <h2><DetailIcon name="layers" />{panelNames.UnitPrices}</h2>
    {groups.size > 0 &&
      <label>Product, supplier, unit and currency
        <select disabled={saved} value={key} onChange={e => setSelected(e.target.value)}>
          {!series.length && <option value={key}>Select a new series</option>}
          {[...groups].map(([value, [price]]) => <option key={value} value={value}>
            {price.product} · {price.supplier} · {price.unit} · {price.currency}
          </option>)}
        </select>
      </label>}
    {series.length ? <>
      <ReportChart key={key} category="Issue date" measure="Gross unit price" currency={series[0].currency}
        field="price" table={table} points={series.map(p => ({
          label: formatDate(p.issuedOn), value: p.unitPrice, sources: p.sources,
          detail: [p.product, p.supplier, p.unit, formatDate(p.issuedOn)].join(' · '),
        }))} />
      <p>{series.length === 1 ? 'One observation. More dates are needed to compare prices.'
        : 'Each observation represents one reviewed row. Dates can repeat.'}</p>
    </> : groups.size ? <p>The selected series has no observations for these filters.</p> : <div className="report-empty">
      <strong>No comparable unit prices</strong>
      <p>Each row needs a description, an explicit unit, a gross unit price and a currency, plus a dated invoice with a supplier.</p>
    </div>}
    <Coverage excluded={excluded} name="Price" />
  </section>;
}

interface Props extends SeriesSelection, CanvasSettings {
  data: Dashboard;
  table: boolean;
  onSupplier: (supplier: string) => void;
}

export function DashboardReports({ data, table, onSupplier, selected, setSelected, layout, onLayout, saved }: Props) {
  const included = data.verified - data.excluded.spending.count;
  const open = useEvidence();
  const dated = data.volume.reduce((count, point) => count + point.count, 0);
  return <>
    <section className="workspace-banner dashboard-kpis" aria-label="Analytics summary">
      <BannerWaves />
      <dl>
        <div><dt><DetailIcon name="compare" />Gross spending</dt>
          {data.totals.length ? data.totals.map(({ currency, total, sources }) =>
            <dd key={currency}><button type="button" className="evidence-total" aria-haspopup="dialog"
              aria-label={'View invoices for ' + formatAmount(total, currency)}
              onClick={() => open({ field: 'total', measure: 'Gross spending', label: 'Filtered total',
                value: formatAmount(total, currency), sources })}>
              {formatAmount(total, currency)}<DetailIcon name="arrow" />
            </button></dd>) : <dd>—</dd>}</div>
        <div><dt><DetailIcon name="check" />Verified invoices</dt><dd>{data.verified}</dd></div>
        <div><dt><DetailIcon name="file" />Included in spending</dt><dd>{included}</dd></div>
        <div><dt><DetailIcon name="layers" />Price observations</dt><dd>{data.prices.length}</dd></div>
      </dl>
      <Coverage excluded={data.excluded.spending} name="Spending" />
    </section>
    {!saved && <CanvasControls layout={layout} onLayout={onLayout} />}
    {!data.verified && !data.prices.length && !data.excluded.prices.count
      ? <section className="workspace-panel report-card">
        <h2><DetailIcon name="search" />No matching verified invoices</h2>
        <p>Clear filters or verify an invoice in Uploads.</p>
      </section>
      : <ReportCanvas layout={layout} panels={{
        MonthlySpend: <SpendingPanels data={data} table={table} />,
        SupplierSpend: <SpendingPanels data={data} table={table} onSupplier={onSupplier} saved={saved} />,
        InvoiceVolume: <section className="workspace-panel report-card volume-report">
          <h2><DetailIcon name="file" />{panelNames.InvoiceVolume}</h2>
          <p>Invoices with an issue date ({dated} of {data.verified}). Select a count to see the invoices.</p>
          {dated ? <ReportChart category="Month" measure="Invoices" field="date" table={table}
            points={data.volume.map(p => ({ label: monthLabel(p.month), value: String(p.count), sources: p.sources }))} />
            : <div className="report-empty">No dated invoices in this selection.</div>}
        </section>,
        UnitPrices: <PricePanel prices={data.prices} excluded={data.excluded.prices} table={table} saved={saved}
          selected={selected} setSelected={setSelected} />,
      }} />}
  </>;
}

function SpendingPanels({ data, table, onSupplier, saved }: {
  data: Dashboard; table: boolean; onSupplier?: Props['onSupplier']; saved?: boolean;
}) {
  const title = onSupplier ? panelNames.SupplierSpend : panelNames.MonthlySpend;
  const rows = onSupplier ? data.bySupplier : data.monthly;
  const icon = onSupplier ? 'vendor' : 'activity';
  if (!data.totals.length) return <section className="workspace-panel report-card">
    <h2><DetailIcon name={icon} />{title}</h2>
    <div className="report-empty">
      <strong>No eligible spending</strong>
      <p>Spending requires a supplier, issue date, gross invoice total and resolved currency.</p>
    </div>
  </section>;
  return <>{data.totals.map(({ currency }) =>
    <section key={currency} className="workspace-panel report-card">
      <h2><DetailIcon name={icon} />{title} <span className="field-count">{currency}</span></h2>
      <p>{onSupplier ? (saved ? 'Select an amount to see invoices.' : 'Select a name to filter or an amount to see invoices.')
        : 'Gross totals include credits. Select a month’s value to see invoices.'}</p>
      <ReportChart category={onSupplier ? 'Supplier' : 'Month'} measure={onSupplier ? 'Supplier spending' : title}
        currency={currency} table={table} onSupplier={onSupplier} saved={saved} field="total"
        points={rows.filter(p => p.currency === currency).map(p =>
          ({ label: onSupplier ? p.label : monthLabel(p.label), value: p.total, count: p.count, sources: p.sources }))} />
    </section>)}</>;
}
