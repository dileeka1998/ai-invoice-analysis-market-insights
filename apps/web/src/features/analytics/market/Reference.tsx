import { useCallback, useState } from 'react';
import { formatDate } from '../../invoices/utils/format';
import { DetailIcon } from '../../jobs/components/DetailIcon';
import { getTrend, observationLabel, type Release } from './market';
import { useMarketData } from './useMarketData';

interface PickerProps {
  title: string;
  options: Release[];
  selected: string;
  saving: boolean;
  onSelect: (value: string) => void;
}

function ReleasePicker({ title, options, selected, onSelect, saving }: PickerProps) {
  const release = options.find(item => item.snapshot === selected);
  return <div className="market-release">
    <label>{title}
      <select value={selected} disabled={!options.length || saving} onChange={e => onSelect(e.target.value)}>
        <option value="">{options.length ? 'Choose a release' : 'No imported releases'}</option>
        {options.map(item => <option value={item.snapshot} key={item.snapshot}>
          {item.releaseLabel} · {item.coverage.count} months · {item.snapshot.slice(0, 8)}
        </option>)}
      </select>
    </label>
    {release && <>
      <p>{release.coverage.first} – {release.coverage.last} · {release.coverage.count} months available
        {!!release.coverage.missing.length && ' · ' + release.coverage.missing.length + ' missing'}</p>
      <details>
        <summary>Source and coverage</summary>
        <p>{release.basis}</p>
        <p><a href={release.sourceUrl} target="_blank" rel="noopener noreferrer">{release.publisher} · {release.releaseLabel}</a>
          {' · Retrieved '}{formatDate(release.retrievedOn)}</p>
        <small>Snapshot {release.snapshot}</small>
        {!!release.coverage.missing.length && <p>Missing months · {release.coverage.missing.join(', ')}</p>}
      </details>
    </>}
  </div>;
}

const monthFormat = new Intl.DateTimeFormat('en-GB', { month: 'short', year: '2-digit', timeZone: 'UTC' });

function Trend({ release, month, onSessionExpired }: { release: Release; month?: string; onSessionExpired: () => void }) {
  const { first, last } = release.coverage;
  const initial = month && month >= first && month <= last ? month : last;
  const [end, setEnd] = useState(initial);
  const [selected, setSelected] = useState(initial);
  const valid = /^\d{4}-(0[1-9]|1[0-2])$/.test(end) && end >= first && end <= last;
  const load = useCallback((signal: AbortSignal) => getTrend(release, end, signal), [release, end]);
  const { data, error } = useMarketData(valid ? load : null, onSessionExpired);
  const maximum = Math.max(1, ...(data ?? []).map(point => Number(point.value)));
  const active = data?.find(point => point.month === selected);
  return <div className="market-trend">
    <div className="market-readout">
      <div aria-live="polite">{active && <>
        <small>{active.month} · per metric tonne</small>
        <strong>{active.value ? observationLabel(active.value, 'USD') : 'No observation'}</strong>
      </>}</div>
      <label>Chart through
        <input type="month" min={first} max={last} value={end} aria-invalid={!valid}
          onChange={e => { setEnd(e.target.value); setSelected(e.target.value); }} />
      </label>
    </div>
    {!valid ? <p role="alert">Choose a month from {first} to {last}.</p>
      : error ? <p role="alert">{error}</p>
      : !data ? <p role="status">Loading prices…</p>
      : <div className="market-plot" role="group" aria-label="Monthly USD prices per metric tonne">
        {data.map(point => <button key={point.month} aria-pressed={selected === point.month}
          aria-label={point.month + ' · ' + (point.value ? observationLabel(point.value, 'USD') : 'Missing')}
          onClick={() => setSelected(point.month)}>
          <i style={{ height: Number(point.value) / maximum * 100 + '%' }} />
          <span>{monthFormat.format(new Date(point.month + '-01T00:00:00Z'))}</span>
        </button>)}
      </div>}
    <p>Explore monthly prices in USD per metric tonne. Changing the chart leaves the invoice month fixed.</p>
  </div>;
}

interface Props {
  releases?: Release[];
  error?: string;
  month?: string;
  showRate: boolean;
  saving: boolean;
  commodity: string;
  rate: string;
  onCommodity: (value: string) => void;
  onRate: (value: string) => void;
  onSessionExpired: () => void;
}

export function Reference({ releases, error, month, showRate, saving, commodity, rate,
  onCommodity, onRate, onSessionExpired }: Props) {
  const release = releases?.find(item => item.snapshot === commodity);
  return <section className="workspace-panel report-card market-reference">
    <h2><DetailIcon name="activity" />Aluminium benchmark</h2>
    <p>World Bank · Primary unalloyed ingots · Minimum purity 99.7%</p>
    {error ? <p role="alert">{error}</p> : !releases ? <p role="status">Loading releases…</p> : <>
      <ReleasePicker title="World Bank release" options={releases.filter(item => item.series === 'wb-aluminium')}
        selected={commodity} onSelect={onCommodity} saving={saving} />
      {showRate && <ReleasePicker title="CBSL release · LKR per USD"
        options={releases.filter(item => item.series === 'cbsl-lkr-per-usd')}
        selected={rate} onSelect={onRate} saving={saving} />}
      {release ? <Trend key={release.snapshot + month} month={month} release={release} onSessionExpired={onSessionExpired} /> :
        <div className="report-empty">
          <strong>Monthly price history</strong>
          {releases.some(item => item.series === 'wb-aluminium')
            ? 'Select a release to explore prices, even without a qualifying purchase.'
            : 'Import a World Bank aluminium release to explore monthly prices.'}
        </div>}
      {month && release && <p>Comparison month · {month}. Each required release must contain this month.</p>}
    </>}
  </section>;
}
