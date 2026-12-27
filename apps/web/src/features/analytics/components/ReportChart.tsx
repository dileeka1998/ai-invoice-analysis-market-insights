import { useLayoutEffect, useRef, useState } from 'react';
import { formatAmount } from '../../invoices/utils/format';
import { useEvidence } from '../evidence/EvidenceDialog';
import type { Evidence } from '../evidence/evidence';
import type { Contribution } from '../api/dashboard';
import { DetailIcon } from '../../jobs/components/DetailIcon';

export interface Observation {
  label: string;
  value: string;
  count?: number;
  sources: Contribution[];
  detail?: string;
}

interface ChartProps {
  points: Observation[];
  category: string;
  measure: string;
  field: Evidence['field'];
  currency?: string;
  table: boolean;
  onSupplier?: (name: string) => void;
  saved?: boolean;
}

function magnitude({ value }: Observation) {
  const [whole, decimals = ''] = value.split('.');
  return BigInt(whole + decimals.padEnd(6, '0'));
}

// Labels retain every decimal. Only the relative size of a bar becomes a CSS percentage.
function scale(points: Observation[]) {
  let min = 0n;
  let max = 0n;
  for (const point of points) {
    const value = magnitude(point);
    if (value < min) min = value;
    if (value > max) max = value;
  }
  const span = max - min || 1n;
  const percent = (n: bigint) => Number(n * 10000n / span) / 100 + '%';
  return {
    zero: percent(-min),
    bar(point: Observation) {
      const value = magnitude(point);
      return { start: percent((value < 0n ? value : 0n) - min), size: percent(value < 0n ? -value : value) };
    },
  };
}

export function ReportChart({ points, category, measure, currency, table, onSupplier, field, saved }: ChartProps) {
  const open = useEvidence();
  const [selection, setSelection] = useState<number>();
  const viewport = useRef<HTMLDivElement>(null);
  const active = selection !== undefined && selection < points.length ? selection : points.length - 1;
  useLayoutEffect(() => {
    const area = viewport.current;
    if (!area) return;
    const reveal = () => {
      const selected = area.querySelector<HTMLElement>('[aria-pressed="true"]');
      if (selected) area.scrollLeft = selected.offsetLeft - (area.clientWidth - selected.offsetWidth) / 2;
    };
    reveal();
    const observer = new ResizeObserver(reveal);
    observer.observe(area);
    return () => observer.disconnect();
  }, [table, points.length]);
  const display = (p: Observation) => currency ? formatAmount(p.value, currency) : p.value;
  const description = (p: Observation) => p.count === undefined ? '' :
    ' · ' + p.count + (p.count === 1 ? ' invoice' : ' invoices');
  const label = (p: Observation) => p.label + ' · ' + display(p) + description(p);
  const title = measure + (currency ? ' (' + currency + ')' : '');
  const inspect = (p: Observation) => open({
    measure, field, label: p.detail ?? p.label, value: display(p), sources: p.sources,
  });
  const action = (p: Observation, index: number) =>
    'View invoices for ' + measure + ' · ' + label(p) + (field === 'price' ? ' · Observation ' + (index + 1) : '');
  if (!points.length) return null;
  const sorted = onSupplier ? [...points].sort((a, b) => {
    const diff = magnitude(b) - magnitude(a);
    return diff < 0n ? -1 : diff > 0n ? 1 : 0;
  }) : points;

  if (table) return <div className="analytics-table">
    <table aria-label={title}>
      <thead><tr><th scope="col">{category}</th>
        {points[0].count !== undefined && <th scope="col">Invoices</th>}
        <th scope="col">{measure}</th></tr></thead>
      <tbody>{sorted.map((p, i) => <tr key={i}>
        <th scope="row">{onSupplier && !saved
          ? <button type="button" onClick={() => onSupplier(p.label)}>{p.label}</button>
          : p.label}</th>
        {p.count !== undefined && <td>{p.count}</td>}
        <td><button type="button" aria-label={action(p, i)} aria-haspopup="dialog"
          onClick={() => inspect(p)}>{display(p)}</button></td>
      </tr>)}</tbody>
    </table>
  </div>;

  const axis = scale(points);
  if (onSupplier) return <div className="supplier-bars">
    {sorted.map((p, i) => {
      const bar = axis.bar(p);
      return <div className="supplier-breakdown" key={p.label}>
        {saved ? <span>{p.label}</span> : <button type="button" className="supplier-filter" onClick={() => onSupplier(p.label)}
          aria-label={'Filter by ' + p.label}>{p.label}</button>}
        <button type="button" aria-label={action(p, i)} aria-haspopup="dialog" onClick={() => inspect(p)}>
          <small>{p.count} {p.count === 1 ? 'invoice' : 'invoices'}</small>
          <strong>{display(p)} <DetailIcon name="arrow" /></strong>
          <span className="supplier-track" aria-hidden="true">
            <span className="analytics-zero" style={{ left: axis.zero }} />
            <span className="analytics-bar" data-credit={p.value.startsWith('-')} style={{ left: bar.start, width: bar.size }} />
          </span>
        </button>
      </div>;
    })}
  </div>;

  return <div className="analytics-timeline">
    <div className="timeline-readout" aria-live="polite">
      <span>{points[active].label}{description(points[active])}</span>
      <button type="button" className="evidence-link" aria-haspopup="dialog" aria-label={'Selected value · ' + action(points[active], active)}
        onClick={() => inspect(points[active])}>{display(points[active])}<DetailIcon name="arrow" /></button>
    </div>
    <div className="timeline-scroll" ref={viewport}>
      <div className="timeline-plot" role="group" aria-label={title}>
        <span className="analytics-zero" style={{ bottom: axis.zero }} aria-hidden="true" />
        {points.map((p, i) => {
          const bar = axis.bar(p);
          return <button type="button" key={i} aria-label={action(p, i)} aria-pressed={active === i} aria-haspopup="dialog"
            onFocus={() => setSelection(i)} onClick={() => { setSelection(i); inspect(p); }}
            onMouseEnter={() => setSelection(i)}>
            <span className="analytics-bar" data-credit={p.value.startsWith('-')}
              style={{ bottom: bar.start, height: bar.size }} />
            <span className="timeline-label">{p.label}</span>
          </button>;
        })}
      </div>
    </div>
  </div>;
}
