import type { MarketReport } from './reports.service';

type Purchase = MarketReport['snapshot']['result']['item'];

function text(value: string | number | null | undefined) {
  return String(value ?? '—').replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&#39;');
}

function source(item: Purchase) {
  return text(item.filename) + ' · ' + text(item.source.id) + ' · Revision ' + text(item.source.revision)
    + ' · Row ID ' + text(item.source.rowId);
}

function price(item: Purchase) {
  if (!item.unitPrice) return 'Unavailable';
  return (item.currency ? text(item.currency) + ' ' : '') + decimal(item.unitPrice)
    + (item.unit ? ' / ' + text(item.unit) : '');
}

// Format the original decimal string. Tiny converted prices must never round to zero.
function decimal(value: string | null) {
  if (value === null) return 'Missing';
  const [whole, fraction = ''] = value.split('.');
  return text(whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + '.' + fraction.replace(/0+$/, '').padEnd(2, '0'));
}

function timestamp(value: Date | string) {
  return new Date(value).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'medium', timeZone: 'UTC' }) + ' UTC';
}

const reasons: Record<string, string> = {
  'incomplete-purchase': 'The verified purchase has missing fields.',
  'nonpositive-purchase': 'The price, amount or quantity is zero or negative.',
  'unsupported-product': 'This product does not qualify for the aluminium ingot series.',
  'incompatible-grade': 'The grade does not meet the documented purity requirements.',
  'unsupported-unit': 'The price unit cannot be converted to a metric weight.',
  'unsupported-currency': 'The price currency is outside the USD and LKR pilot.',
  'incompatible-price-basis': 'The invoice predates the monthly settlement series.',
  'invalid-confirmation': 'The reviewer decision is invalid.',
  'confirmation-required': 'The reviewer had not confirmed this match.',
  'commodity-snapshot-required': 'No World Bank release was selected.',
  'fx-snapshot-required': 'No CBSL release was selected.',
  'commodity-month-missing': 'The selected World Bank release lacks the invoice month.',
  'fx-month-missing': 'The selected CBSL release lacks the invoice month.',
};

export function renderMarketReport({ id, name, savedAt, snapshot }: MarketReport) {
  const { result, aluminium, rate, trend, selected } = snapshot;
  const { item, mapping, comparison, month } = result;
  const maximum = Math.max(1, ...trend.map(point => Number(point.value)));
  const outcome = comparison ? `
    <h2>Comparison for ${text(month)}</h2>
    <aside>Difference per ${text(comparison.unit)}<strong>${text(comparison.currency)} ${decimal(comparison.difference)}
      (${text(comparison.differencePercent)}%)</strong>
      Monthly reference · ${text(comparison.currency)} ${decimal(comparison.referencePrice)} / ${text(comparison.unit)}</aside>
    <p>World Bank · USD ${decimal(result.commodity.value)} per metric tonne
      ${result.fx ? ' × CBSL · LKR ' + decimal(result.fx.value) + ' per USD' : ''}
      ÷ ${text(comparison.unitsPerTonne)} ${text(comparison.unit)} per tonne.</p>
    <p>${text(result.interpretation)} ${result.fx ? 'Multiplying monthly averages may differ from averaging daily conversions.' : ''}</p>`
    : `<h2>No external comparison</h2><p>${text(reasons[result.reason] ?? result.reason)}
      ${result.missingFields.length ? ' Missing ' + text(result.missingFields.map(field =>
        ({ issuedOn: 'issue date', unitPrice: 'gross unit price' } as Record<string, string>)[field] ?? field).join(', ')) : ''}</p>
      <h2>Earlier purchases (${result.history.length})</h2>
      ${result.history.length ? `<p>Same description, unit and currency. Check product and pack equivalence.</p>
      <table><thead><tr><th>Date</th><th>Supplier and source</th><th>Gross unit price</th></tr></thead>
      <tbody>${result.history.map(row => `<tr><td>${text(row.issuedOn)}</td>
        <td>${text(row.supplier)}<br><small>${source(row)}</small></td><td>${price(row)}</td></tr>`).join('')}</tbody></table>`
        : '<p>No eligible history for this purchase.</p>'}`;
  return `<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>${text(name)}</title>
<style>
body{font:16px/1.5 system-ui,sans-serif;color:#143442;max-width:940px;margin:3rem auto;padding:0 4%;overflow-wrap:anywhere}
header{border-top:5px solid #087765;padding-top:1rem}small,footer{color:#49636b}h1,h2{letter-spacing:-.03em;line-height:1.2}
h2{font-size:1.2rem;margin-top:1.7rem;break-after:avoid}aside{background:#edf7f4;border-left:4px solid #087765;padding:1rem}
aside strong{display:block;font-size:1.3rem}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{border-bottom:1px solid #d5e4e3;text-align:left;padding:.5rem}tr,aside,section{break-inside:avoid}
td:last-child,th:last-child{text-align:right}i{display:block;height:.55rem;background:#65b9ab;border-radius:.25rem}
.selected{color:#065a48;font-weight:700}.selected i{background:#087765}footer{border-top:1px solid #cbdad8;margin-top:2rem;font-size:.88rem}
@media print{body{margin:0;padding:0;font-size:10pt;print-color-adjust:exact}}
</style></head><body>
<header><small>MARKET INSIGHTS · PRIVATE SNAPSHOT</small><h1>${text(name)}</h1>
<p>Saved ${timestamp(savedAt)} · Values reflect the records at save time.</p></header>
<aside>${text(item.supplier ?? 'Unknown supplier')} · ${text(item.issuedOn ?? 'Issue date missing')}<strong>${text(item.description ?? 'Missing description')}</strong>
Gross unit price · ${price(item)}<br><small>${source(item)}</small></aside>
${outcome}
${mapping ? `<section><h2>Reviewer confirmation</h2>
<p>Primary unalloyed aluminium ingots · ${text(mapping.confirmation.purityPercent)}% purity · Market and price basis confirmed</p>
<p>${text(mapping.confirmation.evidence)}</p><small>${timestamp(mapping.confirmedAt)}</small></section>` : ''}
${trend.length ? `<h2>World Bank aluminium prices</h2><p>Market context only. Highlighted month · ${text(selected)}.
Invoice month · ${text(month ?? 'Unavailable')}.</p>
<table><thead><tr><th>Month</th><th>Relative price</th><th>USD per metric tonne</th></tr></thead>
<tbody>${trend.map(point => `<tr class="${selected === point.month ? 'selected' : ''}">
<td>${text(point.month)}</td><td><i style="width:${Number(point.value) / maximum * 100}%"></i></td>
<td>${decimal(point.value)}</td></tr>`).join('')}</tbody></table>` : ''}
${[aluminium, rate].map(release => release ? `<section><h2>${text(release.publisher)} · ${text(release.releaseLabel)}</h2>
<p>${text(release.basis)}</p><p>${text(release.sourceUrl)}</p>
<small>Retrieved ${text(release.retrievedOn)} · Snapshot ${text(release.snapshot)}<br>${text(release.reuseNote)}</small></section>` : '').join('')}
<footer><p>Report ${text(id)} · Keep this file private. Check source terms before sharing.</p></footer></body></html>`;
}
