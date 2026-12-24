import { BadRequestException } from '@nestjs/common';
import type { VerifiedQuery } from '../dto/verified-query.dto';
import { project, supplierKey } from '../mappers/verified-invoice';
import type { VerifiedSource } from '../models/verified-invoice';
import { matchesInvoice, spending } from './spending';

export function verifiedSummary(sources: VerifiedSource[], query: VerifiedQuery) {
  if (query.from && query.to && query.from > query.to) {
    throw new BadRequestException('Choose an end date on or after the start date.');
  }
  const search = supplierKey(query.search ?? '');
  const suppliers = new Map<string, string>();
  const currencies = new Set<string>();
  const items = [];
  let included = 0;
  for (const source of sources) {
    if (source.snapshot.status !== 'verified') continue;
    const { invoice } = project(source);
    const { number, filename, currency } = invoice;
    const key = supplierKey(invoice.supplier ?? '');
    if (invoice.supplier && !suppliers.has(key)) suppliers.set(key, invoice.supplier);
    if (currency) currencies.add(currency);
    const eligible = !invoice.issues.length;
    if (search && ![key, number, filename].some(value => value && supplierKey(value).includes(search))) continue;
    if (!matchesInvoice(invoice, query)) continue;
    if (query.eligibility && eligible !== (query.eligibility === 'included')) continue;

    items.push(invoice);
    if (eligible) included++;
  }
  const total = items.length;
  const page = Math.min(query.page, Math.max(1, Math.ceil(total / query.pageSize)));
  const start = (page - 1) * query.pageSize;
  return {
    total, included, page, items: items.slice(start, start + query.pageSize),
    suppliers: [...suppliers.values()].sort((a, b) => a.localeCompare(b)), currencies: [...currencies].sort(),
    groups: spending(items, 'supplier-spend').map(group => ({
      supplier: suppliers.get(supplierKey(group.label)) ?? group.label, currency: group.currency,
      total: group.total, count: group.sources.length,
    })),
  };
}
