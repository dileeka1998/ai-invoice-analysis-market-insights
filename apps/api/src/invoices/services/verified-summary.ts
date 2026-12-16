import { BadRequestException } from '@nestjs/common';
import type { VerifiedQuery } from '../dto/verified-query.dto';
import { project, supplierKey } from '../mappers/verified-invoice';
import type { VerifiedSource } from '../models/verified-invoice';

// The normalizer accepts at most six decimal places. Never round through Number.
function scaled(amount: string) {
  const [whole, fraction = ''] = amount.split('.');
  return BigInt(whole + fraction.padEnd(6, '0'));
}

function totalText(value: bigint) {
  const digits = (value < 0n ? -value : value).toString().padStart(7, '0');
  const decimals = digits.slice(-6).replace(/0+$/, '').padEnd(2, '0');
  return (value < 0n ? '-' : '') + digits.slice(0, -6) + '.' + decimals;
}

export function verifiedSummary(sources: VerifiedSource[], query: VerifiedQuery) {
  if (query.from && query.to && query.from > query.to) {
    throw new BadRequestException('Choose an end date on or after the start date.');
  }
  const search = supplierKey(query.search ?? '');
  const supplier = supplierKey(query.supplier ?? '');
  const suppliers = new Map<string, string>();
  const currencies = new Set<string>();
  const groups = new Map<string, { supplier: string; currency: string; count: number; total: bigint }>();
  const items = [];
  let included = 0;
  for (const source of sources) {
    if (source.snapshot.status !== 'verified') continue;
    const { invoice } = project(source);
    const { number, filename, issuedOn, amount, currency } = invoice;
    const key = supplierKey(invoice.supplier ?? '');
    if (invoice.supplier && !suppliers.has(key)) suppliers.set(key, invoice.supplier);
    if (currency) currencies.add(currency);
    const eligible = !invoice.issues.length;
    if (search && ![key, number, filename].some(value => value && supplierKey(value).includes(search))) continue;
    if (supplier && key !== supplier) continue;
    if (query.currency && currency !== query.currency) continue;
    if (query.from && (!issuedOn || issuedOn < query.from)) continue;
    if (query.to && (!issuedOn || issuedOn > query.to)) continue;
    if (query.eligibility && eligible !== (query.eligibility === 'included')) continue;

    items.push(invoice);
    if (eligible && currency && amount && invoice.supplier) {
      included++;
      const groupId = JSON.stringify([key, currency]);
      const group = groups.get(groupId) ?? { supplier: suppliers.get(key)!, currency, count: 0, total: 0n };
      group.count++;
      group.total += scaled(amount);
      groups.set(groupId, group);
    }
  }
  const total = items.length;
  const page = Math.min(query.page, Math.max(1, Math.ceil(total / query.pageSize)));
  const start = (page - 1) * query.pageSize;
  return {
    total, included, page, items: items.slice(start, start + query.pageSize),
    suppliers: [...suppliers.values()].sort((a, b) => a.localeCompare(b)), currencies: [...currencies].sort(),
    groups: [...groups.values()].map(g => ({ ...g, total: totalText(g.total) }))
      .sort((a, b) => a.supplier.localeCompare(b.supplier) || a.currency.localeCompare(b.currency)),
  };
}
