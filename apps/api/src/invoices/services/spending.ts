import { supplierKey } from '../mappers/verified-invoice';
import type { VerifiedInvoice } from '../models/verified-invoice';
import type { InvoiceFilters } from '../dto/verified-query.dto';

export function matchesInvoice(invoice: VerifiedInvoice, filters: InvoiceFilters) {
  if (filters.supplier && supplierKey(invoice.supplier ?? '') !== supplierKey(filters.supplier)) return false;
  if (filters.currency && invoice.currency !== filters.currency) return false;
  if (filters.from && (!invoice.issuedOn || invoice.issuedOn < filters.from)) return false;
  if (filters.to && (!invoice.issuedOn || invoice.issuedOn > filters.to)) return false;
  return true;
}

export function reference({ id, revision }: VerifiedInvoice) {
  return { id, revision };
}

// The normalizer accepts at most six decimal places. Never round through Number.
export function scaled(amount: string) {
  const [whole, fraction = ''] = amount.split('.');
  return BigInt(whole + fraction.padEnd(6, '0'));
}

function totalText(value: bigint) {
  const digits = (value < 0n ? -value : value).toString().padStart(7, '0');
  const decimals = digits.slice(-6).replace(/0+$/, '').padEnd(2, '0');
  return (value < 0n ? '-' : '') + digits.slice(0, -6) + '.' + decimals;
}

type Bucket = {
  label: string;
  currency: string;
  total: bigint;
  sources: ReturnType<typeof reference>[];
};

// Both the register and the canvas must use identical eligibility and addition rules.
export function spending(invoices: VerifiedInvoice[], metric: 'supplier-spend' | 'monthly-spend' | 'currency-spend') {
  const groups = new Map<string, Bucket>();
  for (const invoice of invoices) {
    const { supplier, issuedOn, currency, amount, issues } = invoice;
    if (issues.length || !supplier || !issuedOn || !currency || !amount) continue;
    const label = metric === 'supplier-spend' ? supplier : metric === 'currency-spend' ? currency : issuedOn.slice(0, 7);
    const key = JSON.stringify([supplierKey(label), currency]);
    const group: Bucket = groups.get(key) ?? { label, currency, total: 0n, sources: [] };
    group.total += scaled(amount);
    group.sources.push(reference(invoice));
    groups.set(key, group);
  }
  return [...groups.values()]
    .sort((a, b) => a.label.localeCompare(b.label, 'en') || a.currency.localeCompare(b.currency))
    .map(group => ({ ...group, total: totalText(group.total) }));
}
