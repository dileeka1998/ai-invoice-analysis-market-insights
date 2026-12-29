import { seriesKey } from '../api/dashboard';
import type { SavedWorkspace, WorkspaceSummary } from '../api/workspaces';
import { panelNames } from '../canvas/layout';
import { fieldNames, guidance } from '../market/market';
import type { Purchase } from '../market/market';
import type { SavedMarket } from '../market/reports';

export type ReportFormat = 'pdf' | 'xlsx' | 'csv' | 'html';
export type Entry = [label: string, value: string | number, unit?: string, detail?: string];
export interface Section { title: string; rows: Entry[]; bars?: boolean }
export interface Report extends WorkspaceSummary { title: string; sections: Section[] }

export function analyticsReport({ id, name, savedAt, snapshot }: SavedWorkspace): Report {
  const { data, filters, layout, series, table } = snapshot;
  const sections: Section[] = [{ title: 'Overview', rows: [
    ['Supplier', filters.supplier || 'All suppliers'], ['Currency', filters.currency || 'All currencies'],
    ['From', filters.from || 'Any date'], ['Through', filters.to || 'Any date'],
    ['View', table ? 'Tables' : 'Charts'], ['Verified invoices', data.verified],
    ['Included in spending', data.verified - data.excluded.spending.count],
    ...data.totals.map((p): Entry => ['Gross spending', p.total, p.currency]),
  ] }];
  for (const panel of layout) {
    let rows: Entry[];
    if (panel === 'InvoiceVolume') {
      rows = data.volume.map(p => [p.month, p.count, p.count === 1 ? 'invoice' : 'invoices']);
    } else if (panel === 'UnitPrices') {
      rows = data.prices.filter(p => seriesKey(p) === series).map(p =>
        [p.issuedOn, p.unitPrice, p.currency + ' / ' + p.unit, p.product + ' · ' + p.supplier]);
    } else {
      const points = panel === 'MonthlySpend' ? data.monthly : data.bySupplier;
      rows = data.totals.flatMap(({ currency }) => {
        const group = points.filter(p => p.currency === currency);
        if (panel === 'SupplierSpend') group.sort((a, b) => Number(b.total) - Number(a.total));
        return group.map((p): Entry => [p.label, p.total, currency, p.count + (p.count === 1 ? ' invoice' : ' invoices')]);
      });
    }
    sections.push({ title: panelNames[panel], bars: !table && !!rows.length,
      rows: rows.length ? rows : [['Status', 'No eligible observations']] });
  }
  sections.push({ title: 'Exclusions', rows: Object.entries(data.excluded).map(([key, value]) =>
    [key === 'prices' ? 'Unit prices' : 'Spending', value.count, '', Object.entries(value.reasons)
      .map(([reason, count]) => reason + ' (' + count + ')').join(', ')]) });
  return { id, name, savedAt, title: 'Verified invoice analytics', sections };
}

function source(p: Purchase) {
  return [p.filename, p.source.id, 'Revision ' + p.source.revision, 'Row ID ' + p.source.rowId].join(' · ');
}

export function marketReport({ id, name, savedAt, snapshot }: SavedMarket): Report {
  const { result, aluminium, rate, selected, trend } = snapshot;
  const { item, comparison, mapping, history, commodity, fx } = result;
  const sections: Section[] = [{ title: 'Verified purchase', rows: [
    ['Supplier', item.supplier || 'Unknown supplier'], ['Issue date', item.issuedOn || 'Missing'],
    ['Description', item.description || 'Missing'],
    ['Gross unit price', item.unitPrice ?? 'Unavailable', [item.currency, item.unit].filter(Boolean).join(' / ')],
    ['Source', source(item)],
  ] }];
  if (comparison) {
    const unit = comparison.currency + ' / ' + comparison.unit;
    const rows: Entry[] = [
      ['Invoice month', result.month ?? 'Missing'],
      ['World Bank price', commodity?.value ?? 'Missing', 'USD / tonne'],
    ];
    if (fx) rows.push(['CBSL rate', fx.value ?? 'Missing', 'LKR / USD']);
    rows.push(['Units per tonne', comparison.unitsPerTonne, comparison.unit],
      ['Monthly reference', comparison.referencePrice, unit],
      ['Difference', comparison.difference, unit], ['Relative difference', comparison.differencePercent, '%'],
      ['Interpretation', result.interpretation ?? 'Monthly reference only.']);
    sections.push({ title: 'Purchase comparison', rows });
  } else {
    const rows: Entry[] = [['Status', result.status === 'internal-history' ? 'Earlier purchases available' : 'No benchmark match']];
    if (result.reason) rows.push(['Reason', guidance[result.reason]]);
    if (result.missingFields.length) rows.push(['Missing fields', result.missingFields.map(key => fieldNames[key]).join(', ')]);
    sections.push({ title: 'Purchase comparison', rows });
    sections.push({ title: 'Earlier purchases', rows: history?.length ? history.map(p =>
      [p.issuedOn ?? 'Missing', p.unitPrice ?? 'Missing', p.currency + ' / ' + p.unit, p.supplier + ' · ' + source(p)])
      : [['Status', 'No eligible earlier purchases']] });
  }
  if (mapping) sections.push({ title: 'Reviewer confirmation', rows: [
    ['Confirmed at', mapping.confirmedAt], ['Purity', mapping.confirmation.purityPercent, '%'],
    ['Product', 'Primary unalloyed aluminium ingots'], ['Market and price basis', 'Confirmed'],
    ['Evidence', mapping.confirmation.evidence],
  ] });
  if (trend.length) sections.push({ title: 'Aluminium price history', bars: true, rows: trend.map(point =>
    [point.month, point.value ?? 'Missing', 'USD / tonne', selected === point.month ? 'Selected chart month' : '']) });
  for (const release of [aluminium, rate]) {
    if (release) sections.push({ title: release.publisher, rows: [
      ['Release', release.releaseLabel], ['Retrieved', release.retrievedOn], ['Basis', release.basis],
      ['Snapshot', release.snapshot], ['Source', release.sourceUrl], ['Reuse', release.reuseNote],
    ] });
  }
  return { id, name, savedAt, title: 'Market insights', sections };
}
