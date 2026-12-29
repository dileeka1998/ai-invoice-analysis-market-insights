import { formatAmount, formatDate } from '../../invoices/utils/format';
import { DetailIcon } from '../../jobs/components/DetailIcon';
import { useEvidence } from '../evidence/EvidenceDialog';
import { fieldNames, guidance, observationLabel, price, rowPath } from './market';
import type { Confirmation, Purchase, Result } from './market';

export function SourceButton({ item }: { item: Purchase }) {
  const open = useEvidence();
  return <button type="button" aria-haspopup="dialog" onClick={() => open({
    measure: 'Verified purchase', label: item.description || 'Missing description',
    field: 'price', value: price(item), sources: [item.source],
  })}><DetailIcon name="file" />Inspect invoice</button>;
}

interface Props {
  result?: Result;
  saving: boolean;
  error: string;
  decide?: (decision: Confirmation | null) => void;
}

function ConfirmationForm({ saving, decide }: Required<Pick<Props, 'saving' | 'decide'>>) {
  return <form className="market-confirm" onSubmit={event => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const evidence = String(form.get('evidence')).trim();
    if (!evidence || !form.has('market') || !form.has('basis') || !form.has('product')) return;
    decide({ product: 'primary-unalloyed-aluminium-ingot', purityPercent: Number(form.get('purity')),
      marketComparable: true, priceBasisComparable: true, evidence });
  }}>
    <label>Purity (%)
      <input name="purity" type="number" required min="99.7" max="100" step="0.0001" placeholder="99.7 to 100" />
    </label>
    <label><input type="checkbox" required name="product" />The evidence identifies primary unalloyed aluminium ingots.</label>
    <label><input type="checkbox" required name="market" />The purchase market is comparable to the LME market.</label>
    <label><input type="checkbox" required name="basis" />I checked freight, delivery and taxes against the settlement price basis.</label>
    <label>Evidence for this row
      <textarea name="evidence" required maxLength={500} rows={3} placeholder="Identify the grade certificate and relevant purchase terms."
        onChange={e => e.target.setCustomValidity(e.target.value.trim() ? '' : 'Describe the evidence for this match.')} />
    </label>
    <button className="primary" disabled={saving}>{saving ? 'Saving…' : 'Confirm match'}</button>
  </form>;
}

function MatchedPrices({ result }: { result: Result }) {
  const { comparison, item, commodity, fx, interpretation } = result;
  if (!comparison || !commodity || !item.unitPrice) return null;
  const { currency, unit, difference, differencePercent, referencePrice, unitsPerTonne } = comparison;
  const maximum = Math.max(Number(item.unitPrice), Number(referencePrice));
  return <>
    <div className="market-difference">
      <span>Difference per {unit}</span>
      <strong>{formatAmount(difference, currency)}</strong>
      <span>{Number(differencePercent) > 0 ? '+' : ''}{differencePercent}% vs reference</span>
    </div>
    {[['Purchase', item.unitPrice], ['Monthly reference', referencePrice]].map(([name, value]) =>
      <div className="market-bar" key={name}>
        <span>{name}</span><strong>{formatAmount(value, currency)} / {unit}</strong>
        <div aria-hidden="true"><i style={{ width: Number(value) / maximum * 100 + '%' }} /></div>
      </div>)}
    <p>World Bank · {commodity.month} · {observationLabel(commodity.value, 'USD')} per metric tonne
      {fx && <> × CBSL · {fx.month} · {observationLabel(fx.value, 'LKR')} per USD</>}
      {' ÷ '}{unitsPerTonne.toLocaleString('en-US')} {unit} per tonne.</p>
    <p>{interpretation} {fx && 'The product of two monthly averages can differ from the average of daily conversions.'}</p>
  </>;
}

export function Comparison({ result, decide, saving, error }: Props) {
  const mapping = result?.mapping;
  return <section className="workspace-panel report-card market-comparison">
    <h2><DetailIcon name="compare" />Purchase comparison
      {result?.month && <span className="field-count">{result.month}</span>}
    </h2>
    {result?.comparison && <MatchedPrices result={result} />}
    {result?.reason && <div className="market-guidance" role="status">
      <strong>{result.missingFields.length ? 'Missing ' + result.missingFields.map(field => fieldNames[field]).join(', ')
        : result.reason === 'confirmation-required' ? 'Reviewer confirmation needed'
        : result.status === 'internal-history' ? 'Earlier purchases available' : 'No benchmark match'}</strong>
      <p>{guidance[result.reason]}</p>
    </div>}
    {!result && <p>Select a verified line item to check whether it qualifies.</p>}
    {/* A release change reloads the comparison. Preserve the draft only for this revision and row. */}
    {decide && (!result || result.reason === 'confirmation-required') && <div hidden={!result}>
      <ConfirmationForm saving={saving || !result} decide={decide} />
    </div>}
    {mapping && <div className="market-decision">
      <strong><DetailIcon name="check" />Confirmed · {mapping.confirmation.purityPercent}% purity</strong>
      <p>{mapping.confirmation.evidence}</p>
      <small>{new Date(mapping.confirmedAt).toLocaleString()}</small>
      {decide && <button className="secondary" disabled={saving} onClick={() => {
        if (window.confirm('Revoke the confirmation for this verified row?')) decide(null);
      }}>Revoke confirmation</button>}
    </div>}
    {error && <p className="error" role="alert">{error}</p>}
  </section>;
}

export function History({ result }: { result?: Result }) {
  if (!result || result.comparison) return null;
  const history = result.history ?? [];
  return <section className="workspace-panel report-card market-history" data-empty={!history.length}>
    <h2><DetailIcon name="clock" />Earlier purchases <span className="field-count">{history.length}</span></h2>
    {history.length ? <>
      <p>Verified rows with the same description, currency and unit across suppliers. Check product and pack equivalence.</p>
      <div className="analytics-table">
        <table aria-label="Earlier verified purchases">
          <thead><tr><th>Issue date</th><th>Supplier</th><th>Gross unit price</th><th>Source</th></tr></thead>
          <tbody>{history.map(item => <tr key={rowPath(item.source)}>
            <th scope="row">{formatDate(item.issuedOn)}</th><td>{item.supplier}</td>
            <td>{price(item)}</td><td><SourceButton item={item} /></td>
          </tr>)}</tbody>
        </table>
      </div>
    </> : <p>{result.reason === 'incomplete-purchase' || result.reason === 'nonpositive-purchase'
      ? 'History requires a complete, positive purchase. Check the fields above.'
      : 'No earlier verified purchases share this description, currency and unit.'}</p>}
  </section>;
}
