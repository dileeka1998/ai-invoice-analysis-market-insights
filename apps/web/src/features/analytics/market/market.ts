import { request } from '../../../shared/api/client';
import type { InvoiceDetail } from '../../invoices/api/invoices';
import { formatAmount } from '../../invoices/utils/format';

export interface Release {
  series: 'wb-aluminium' | 'cbsl-lkr-per-usd';
  snapshot: string;
  releaseLabel: string;
  publisher: string;
  sourceUrl: string;
  retrievedOn: string;
  basis: string;
  reuseNote: string;
  coverage: { first: string; last: string; count: number; missing: string[] };
}

interface Observation extends Release {
  month: string;
  value: string | null;
}

export interface RowRef {
  id: string;
  revision: number;
  rowId: number;
}

export type Purchase = Pick<InvoiceDetail['lineItems'][number], 'description' | 'unit' | 'currency' | 'unitPrice'> & {
  source: RowRef;
  filename: string;
  supplier: string | null;
  issuedOn: string | null;
};

export const fieldNames = {
  supplier: 'supplier', issuedOn: 'issue date', description: 'description', unit: 'unit',
  currency: 'resolved currency', unitPrice: 'gross unit price',
};

export const guidance = {
  'incomplete-purchase': 'Check the source in Uploads, correct the review and verify it again. Leave unknown values blank.',
  'nonpositive-purchase': 'The price and any recorded quantity or amount must be positive. Check the row for a credit or zero.',
  'unsupported-product': 'This description does not identify a qualifying primary aluminium ingot.',
  'incompatible-grade': 'Check the stated purity against the evidence. It must match the grade and be at least 99.7%.',
  'unsupported-unit': 'The price must be per gram, kilogram or metric tonne. Check the printed unit.',
  'unsupported-currency': 'Only USD and LKR prices are supported.',
  'incompatible-price-basis': 'Settlement prices are available from January 2005. Earlier cash prices use a different basis.',
  'invalid-confirmation': 'Revoke this decision and check the evidence before confirming again.',
  'confirmation-required': 'Check the product and purchase terms against the monthly settlement series before confirming.',
  'commodity-snapshot-required': 'Choose a World Bank release for the invoice month.',
  'fx-snapshot-required': 'Choose a CBSL monthly exchange rate release for this LKR purchase.',
  'commodity-month-missing': 'The World Bank release has no price for the invoice month. Choose a release covering that month.',
  'fx-month-missing': 'The CBSL release has no rate for the invoice month. Choose a release covering that month.',
};

export interface Confirmation {
  product: 'primary-unalloyed-aluminium-ingot';
  purityPercent: number;
  marketComparable: true;
  priceBasisComparable: true;
  evidence: string;
}

export interface Result {
  version: string;
  item: Purchase;
  month: string | null;
  status: 'matched' | 'internal-history' | 'unavailable';
  mapping: { confirmation: Confirmation; confirmedAt: string } | null;
  reason?: keyof typeof guidance;
  missingFields: (keyof typeof fieldNames)[];
  history?: Purchase[];
  commodity?: Observation;
  fx?: Observation | null;
  comparison: null | {
    unit: string; currency: string; unitsPerTonne: number; referencePrice: string;
    difference: string; differencePercent: string;
  };
  interpretation?: string;
}

export const rowPath = (ref: RowRef) => [encodeURIComponent(ref.id), ref.revision, ref.rowId].join('/');

export async function getReleases(signal: AbortSignal) {
  const rows = await request<(Release | { snapshot: null })[]>('market/series', { signal });
  return rows.filter((row): row is Release => row.snapshot !== null);
}

export function getComparison(ref: RowRef, commodity: string, fx: string, signal: AbortSignal) {
  const params = new URLSearchParams();
  if (commodity) params.set('commodity', commodity);
  if (fx) params.set('fx', fx);
  return request<Result>('market/comparisons/' + rowPath(ref) + (params.size ? '?' + params : ''), { signal });
}

export function saveDecision(ref: RowRef, decision: Confirmation | null) {
  return request<unknown>('market/mappings/' + rowPath(ref), decision
    ? { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(decision) }
    : { method: 'DELETE' });
}

export function price(item: Purchase) {
  return formatAmount(item.unitPrice, item.currency) + (item.unit && item.unitPrice ? ' / ' + item.unit : '');
}

// Keep gaps in their calendar positions. A chart window never chooses the comparison month.
export function monthsThrough(end: string, first: string) {
  const [year, month] = end.split('-').map(Number);
  return Array.from({ length: 6 }, (_, i) =>
    new Date(Date.UTC(year, month - 6 + i, 1)).toISOString().slice(0, 7)).filter(date => date >= first);
}

export function getTrend(release: Release, end: string, signal: AbortSignal) {
  return Promise.all(monthsThrough(end, release.coverage.first).map(async month => {
    if (release.coverage.missing.includes(month)) return { month, value: null };
    const { value } = await request<Observation>('market/snapshots/' + release.snapshot + '/' + month, { signal });
    return { month, value };
  }));
}

export function observationLabel(value: string | null, currency: string) {
  return formatAmount(value?.replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '') ?? null, currency);
}
