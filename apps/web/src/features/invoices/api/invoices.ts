import { request } from '../../../shared/api/client';

export interface Invoice {
  id: string;
  number: string;
  supplier: string;
  issuedOn: string;
  amountMinor: number;
  currency: string;
}

export function getInvoices(signal: AbortSignal) {
  return request<Invoice[]>('invoices', { signal });
}

export function getInvoice(id: string) {
  return request<Invoice>(`invoices/${encodeURIComponent(id)}`);
}
