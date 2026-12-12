import type { Invoice } from '../api/invoices';

const dateFormat = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeZone: 'UTC' });

export function formatDate(date: string) {
  return dateFormat.format(new Date(`${date}T00:00:00Z`));
}

export function formatAmount(invoice: Invoice) {
  const format = new Intl.NumberFormat('en-LK', { style: 'currency', currency: invoice.currency });
  const decimals = format.resolvedOptions().maximumFractionDigits ?? 2;
  return format.format(invoice.amountMinor / 10 ** decimals);
}
