import { Injectable } from '@nestjs/common';
import { createHash } from 'node:crypto';
import { AnalyticsQuery, validateFilters } from '../dto/analytics-query.dto';
import type { InvoiceFilters } from '../dto/verified-query.dto';
import { normalizedRows, project, supplierKey } from '../mappers/verified-invoice';
import type { VerifiedInvoice, VerifiedSource } from '../models/verified-invoice';
import { InvoicesRepository } from '../repositories/invoices.repository';
import { matchesInvoice, reference, spending } from './spending';

type Filters = Omit<AnalyticsQuery, 'metric'>;
type Source = ReturnType<typeof reference>;
type Exclusion = Source & { rowId?: number; issues: string[] };

function monthlyVolume(invoices: VerifiedInvoice[]) {
  const months = new Map<string, Source[]>();
  for (const invoice of invoices) {
    if (!invoice.issuedOn) continue;
    const month = invoice.issuedOn.slice(0, 7);
    const sources = months.get(month) ?? [];
    sources.push(reference(invoice));
    months.set(month, sources);
  }
  return [...months].sort(([a], [b]) => a.localeCompare(b))
    .map(([month, sources]) => ({ month, count: sources.length, sources }));
}

function invoiceReport(records: VerifiedSource[], filters: Filters, metric: Exclude<AnalyticsQuery['metric'], 'product-prices'>) {
  const included: VerifiedInvoice[] = [];
  const excluded: Exclusion[] = [];
  for (const source of records) {
    const { invoice } = project(source);
    if (!matchesInvoice(invoice, filters)) continue;
    const issues = metric === 'invoice-volume' ? (invoice.issuedOn ? [] : ['Issue date']) : invoice.issues;
    if (issues.length) excluded.push({ ...reference(invoice), issues });
    else included.push(invoice);
  }
  const points = metric === 'invoice-volume' ? monthlyVolume(included)
    : spending(included, metric).map(({ label, ...point }) => metric === 'supplier-spend'
      ? { supplier: label, ...point } : { month: label, ...point });
  return { points, excluded };
}

function priceRecord(source: VerifiedSource) {
  const record = project(source);
  return { invoice: record.invoice, rows: normalizedRows(record), currencyUnresolved: source.snapshot.currencyUnresolved };
}

function priceReport(records: ReturnType<typeof priceRecord>[], { currency, product, unit, ...invoiceFilters }: Filters) {
  const points = [];
  const suppliers = new Map<string, string>();
  const excluded: Exclusion[] = [];
  for (const record of records) {
    const { invoice } = record;
    if (!matchesInvoice(invoice, invoiceFilters)) continue;
    const { supplier, issuedOn } = invoice;
    if (!record.rows.length && !product && !unit && !currency) {
      excluded.push({ ...reference(invoice), issues: ['No line items'] });
    }
    for (const row of record.rows) {
      // Row currency can differ from document currency. Never filter prices by the header.
      if (currency && row.currency !== currency) continue;
      if (product && row.description !== product) continue;
      if (unit && row.unit !== unit) continue;
      const ref = { ...reference(invoice), rowId: row.id };
      if (!supplier || !issuedOn || !row.description || !row.unit || !row.unitPrice || !row.currency || record.currencyUnresolved) {
        const issues: string[] = [];
        if (!supplier) issues.push('Supplier');
        if (!issuedOn) issues.push('Issue date');
        if (!row.description) issues.push('Description');
        if (!row.unit) issues.push('Unit');
        if (!row.unitPrice) issues.push('Gross unit price');
        if (!row.currency || record.currencyUnresolved) issues.push('Currency');
        excluded.push({ ...ref, issues });
        continue;
      }
      const key = supplierKey(supplier);
      const displayName = suppliers.get(key) ?? supplier;
      suppliers.set(key, displayName);
      points.push({
        supplier: displayName, issuedOn, product: row.description, unit: row.unit, currency: row.currency,
        unitPrice: row.unitPrice, sources: [ref],
      });
    }
  }
  // One observation per reviewed row. No weighting, interpolation or invented quantity.
  points.sort((a, b) => a.issuedOn.localeCompare(b.issuedOn) ||
    a.sources[0].id.localeCompare(b.sources[0].id) || a.sources[0].rowId - b.sources[0].rowId);
  return { points, excluded };
}

function exclusions(records: { issues: string[] }[]) {
  const counts = new Map<string, number>();
  for (const { issues } of records) {
    for (const issue of issues) counts.set(issue, (counts.get(issue) ?? 0) + 1);
  }
  return { count: records.length, reasons: Object.fromEntries(counts) };
}

@Injectable()
export class AnalyticsService {
  constructor(private readonly invoices: InvoicesRepository) {}

  async dashboard(ownerId: string, query: InvoiceFilters) {
    const filters = validateFilters({ ...query, metric: 'supplier-spend' });
    // Resolve every panel and its filter options from the same review revisions.
    const records = (await this.invoices.verified(ownerId, { includeLineItems: true }))
      .filter(source => source.snapshot.status === 'verified').map(priceRecord);
    const suppliers = new Map<string, string>();
    const currencies = new Set<string>();
    const matches: VerifiedInvoice[] = [];
    for (const { invoice, rows } of records) {
      const { supplier, currency } = invoice;
      if (supplier && !suppliers.has(supplierKey(supplier))) suppliers.set(supplierKey(supplier), supplier);
      if (currency) currencies.add(currency);
      for (const row of rows) if (row.currency) currencies.add(row.currency);
      if (matchesInvoice(invoice, filters)) matches.push(invoice);
    }
    const prices = priceReport(records, filters);
    const omitted = matches.filter(invoice => invoice.issues.length);
    const breakdown = (metric: 'monthly-spend' | 'supplier-spend') =>
      spending(matches, metric).map(({ label, total, currency, sources }) =>
        ({ label, total, currency, count: sources.length, sources }));
    const dashboard = {
      suppliers: [...suppliers.values()].sort((a, b) => a.localeCompare(b)),
      currencies: [...currencies].sort(),
      verified: matches.length,
      totals: spending(matches, 'currency-spend').map(({ total, currency, sources }) => ({ total, currency, sources })),
      monthly: breakdown('monthly-spend'),
      bySupplier: breakdown('supplier-spend'),
      volume: monthlyVolume(matches),
      prices: prices.points,
      excluded: { spending: exclusions(omitted), prices: exclusions(prices.excluded) },
    };
    // Bind a save to the exact filtered result the user saw, including source revisions.
    const { supplier, currency, from, to } = filters;
    const version = createHash('sha256')
      .update(JSON.stringify([ownerId, supplier, currency, from, to, dashboard])).digest('hex');
    return { ...dashboard, version };
  }

  async report(ownerId: string, query: AnalyticsQuery) {
    const filters = validateFilters(query);
    const metric = query.metric;
    const records = (await this.invoices.verified(ownerId, { includeLineItems: metric === 'product-prices' }))
      .filter(source => source.snapshot.status === 'verified');
    const result = metric === 'product-prices'
      ? priceReport(records.map(priceRecord), filters)
      : invoiceReport(records, filters, metric);
    const contributors = new Set<string>();
    for (const point of result.points) for (const ref of point.sources) contributors.add(ref.id);
    return { metric, filters, contributingInvoices: contributors.size, ...result };
  }
}
