import { Invoice } from '../models/invoice';

export function toPublicInvoice(invoice: Invoice) {
  const { id, number, supplier, issuedOn, amountMinor, currency } = invoice;
  return { id, number, supplier, issuedOn, amountMinor, currency };
}
