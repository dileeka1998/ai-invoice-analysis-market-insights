import { request } from '../../../shared/api/client';

export interface Invoice {
  id: string;
  filename: string;
  revision: number;
  verifiedAt: string;
  number: string | null;
  supplier: string | null;
  issuedOn: string | null;
  amount: string | null;
  currency: string | null;
  issues: string[];
}

export interface InvoiceDetail extends Invoice {
  totalFieldId?: string;
  lineItems: {
    id: number; description: string | null; quantity: string | null; unit: string | null;
    unitPrice: string | null; amount: string | null; currency: string | null;
    otherFields: { id: string; label: string; printedLabel?: string; value: string }[];
  }[];
}

export interface SupplierTotal {
  supplier: string;
  currency: string;
  count: number;
  total: string;
}

export interface InvoicePage {
  total: number;
  included: number;
  page: number;
  items: Invoice[];
  suppliers: string[];
  currencies: string[];
  groups: SupplierTotal[];
}

export const defaultFilters = {
  search: '', from: '', to: '', supplier: '', currency: '', eligibility: '', page: 1, pageSize: 10,
};
export type Filters = typeof defaultFilters;

export function getInvoices(filters: Filters, signal: AbortSignal) {
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(filters)) if (value) params.set(name, String(value));
  return request<InvoicePage>(`invoices/verified?${params}`, { signal });
}

export function getInvoice(id: string, signal: AbortSignal) {
  return request<InvoiceDetail>(`invoices/verified/${encodeURIComponent(id)}`, { signal });
}
