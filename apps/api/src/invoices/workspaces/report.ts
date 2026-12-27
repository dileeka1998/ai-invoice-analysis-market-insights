import { panelNames, seriesKey } from './workspace';
import type { Dashboard, Workspace } from './workspace';
import { scaled } from '../services/spending';

function escape(value: string | number) {
  return String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&#39;');
}

function money(amount: string, currency: string) {
  const [whole, fraction = ''] = amount.split('.');
  return currency + ' ' + whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + '.' + fraction.padEnd(2, '0');
}

type Line = { label: string; value: string; count?: number };

// Only chart widths use floating point. All displayed amounts come from the saved decimal strings.
function block(title: string, label: string, lines: Line[], table: boolean, currency?: string) {
  const amounts = lines.map(row => Number(row.value));
  const low = amounts.reduce((a, b) => Math.min(a, b), 0);
  const high = amounts.reduce((a, b) => Math.max(a, b), 0);
  const span = high - low || 1;
  const counts = lines[0]?.count !== undefined;
  const rows = lines.map((row, i) => {
    const start = (Math.min(0, amounts[i]) - low) * 100 / span;
    const size = Math.abs(amounts[i]) * 100 / span;
    const chart = table ? '' : `<td><div class="track"><i style="left:${start}%;width:${size}%;background:${
      amounts[i] < 0 ? '#b34f27' : '#087765'}"></i></div></td>`;
    return `<tr><th scope="row">${escape(row.label)}</th>${chart}
      ${counts ? '<td>' + escape(row.count!) + '</td>' : ''}
      <td>${escape(currency ? money(row.value, currency) : row.value)}</td></tr>`;
  }).join('');
  return `<section><h2>${escape(title)}</h2>${lines.length ? `<table><thead><tr>
    <th>${escape(label)}</th>${table ? '' : '<th>Relative value</th>'}
    ${counts ? '<th>Invoices</th>' : ''}<th>${currency ? 'Amount' : 'Invoices'}</th>
    </tr></thead><tbody>${rows}</tbody></table>` : '<p>No eligible observations.</p>'}</section>`;
}

function exclusions(name: string, group: Dashboard['excluded']['spending']) {
  const reasons = Object.entries(group.reasons).map(([issue, n]) => escape(issue) + ' (' + n + ')');
  return '<p>' + name + ' exclusions (' + group.count + ')' + (reasons.length ? ' · ' + reasons.join(', ') : '') + '</p>';
}

export function renderReport(item: Workspace) {
  const { filters, layout, table, series, data } = item.snapshot;
  const panels = layout.map(panel => {
    const title = panelNames[panel];
    if (panel === 'InvoiceVolume') {
      return block(title, 'Issue month', data.volume.map(p => ({ label: p.month, value: String(p.count) })), table);
    }
    if (panel === 'UnitPrices') {
      const prices = data.prices.filter(p => seriesKey(p) === series);
      const first = prices[0];
      const caption = first ? [title, first.product, first.supplier, 'per ' + first.unit, first.currency].join(' · ') : title;
      return block(caption, 'Issue date', prices.map(p => ({ label: p.issuedOn, value: p.unitPrice })), table, first?.currency);
    }
    const monthly = panel === 'MonthlySpend';
    const label = monthly ? 'Issue month' : 'Supplier';
    if (!data.totals.length) return block(title, label, [], table);
    return data.totals.map(({ currency }) => {
      const points = (monthly ? data.monthly : data.bySupplier).filter(p => p.currency === currency);
      if (!monthly) points.sort((a, b) => {
        const diff = scaled(b.total) - scaled(a.total);
        return diff > 0n ? 1 : diff < 0n ? -1 : 0;
      });
      return block(title + ' · ' + currency, label, points.map(p =>
        ({ label: p.label, value: p.total, count: p.count })), table, currency);
    }).join('');
  }).join('');
  const totals = data.totals.map(p => escape(money(p.total, p.currency))).join(' · ') || '—';
  const saved = new Date(item.savedAt);
  const timestamp = saved.toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'medium', timeZone: 'UTC' });
  const dates = filters.from && filters.to ? filters.from + ' to ' + filters.to + ' (inclusive)'
    : filters.from ? 'From ' + filters.from : filters.to ? 'Through ' + filters.to : 'All issue dates';
  return `<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>${escape(item.name)}</title>
<style>
body{font:16px/1.5 system-ui,sans-serif;color:#153342;max-width:960px;margin:3rem auto;padding:0 4%;overflow-wrap:anywhere}
h1,h2{line-height:1.2;letter-spacing:-.03em}h2{font-size:1.2rem;margin-top:2rem;break-after:avoid}
small{color:#216453;font-weight:600}header{border-top:5px solid #087765;padding-top:1rem}
aside{background:#edf7f4;border-left:4px solid #087765;padding:1rem}aside strong{display:block;font-size:1.4rem}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{border-bottom:1px solid #d5e4e3;text-align:right;padding:.65rem .35rem}
th:first-child{text-align:left}tbody th{font-weight:500}thead{color:#375a64;font-size:.85rem}
tr{break-inside:avoid}.track{position:relative;background:#e8eeee;height:.6rem}i{position:absolute;height:100%}
footer{border-top:1px solid #cbdad8;margin-top:2rem;color:#45616d;font-size:.88rem}
@media print{body{margin:0;padding:0;font-size:11pt;print-color-adjust:exact}}
</style></head><body><header><small>VERIFIED INVOICE ANALYTICS · ${table ? 'TABLES' : 'CHARTS'}</small>
<h1>${escape(item.name)}</h1><p>Saved <time datetime="${saved.toISOString()}">${timestamp} UTC</time></p>
<p>${escape(filters.supplier || 'All suppliers')} · ${escape(filters.currency || 'All currencies')} · ${escape(dates)}</p></header>
<aside>Gross spending<strong>${totals}</strong>${data.verified} verified invoice${data.verified === 1 ? '' : 's'} ·
${data.verified - data.excluded.spending.count} included in spending · ${data.prices.length} price observation${data.prices.length === 1 ? '' : 's'}</aside>
${panels}<footer>${exclusions('Spending', data.excluded.spending)}${exclusions('Price', data.excluded.prices)}
<p>Reasons can overlap. Totals include credits. Currencies are kept separate. Each price represents one reviewed row.
Summary counts cover all filtered records. This report preserves the values at save time.</p>
<small>Workspace ${escape(item.id)}</small></footer></body></html>`;
}
