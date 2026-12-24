import type { InvoiceDetail } from '../../invoices/api/invoices';
import type { InvoiceReview } from '../../review/api/review';
import type { Contribution } from '../api/dashboard';

export interface Evidence {
  measure: string;
  label: string;
  value: string;
  sources: Contribution[];
  field: 'total' | 'date' | 'price';
}

export interface Contributor {
  invoice: InvoiceDetail;
  row?: InvoiceDetail['lineItems'][number];
}

export function resolveContributor(ref: Contribution, invoice: InvoiceDetail): Contributor | null {
  if (invoice.id !== ref.id || invoice.revision !== ref.revision) return null;
  if (ref.rowId === undefined) return { invoice };
  const row = invoice.lineItems.find(item => item.id === ref.rowId);
  return row ? { invoice, row } : null;
}

export function sourceSelection({ invoice, row }: Contributor, review: InvoiceReview, field: Evidence['field']) {
  if (review.status !== 'verified' || review.revision !== invoice.revision) return null;
  const fields = field === 'price'
    ? review.lineItems.find(item => item.id === row?.id)?.fields
    : review.headerFields;
  if (!fields) return null;
  const candidates = fields.filter(item => item.value.trim() && (field === 'total'
    ? item.id === invoice.totalFieldId
    : item.label === (field === 'date' ? 'date_issue' : 'line_item_unit_price_gross')));
  const selected = candidates.find(item => item.manualSource || item.source) ?? candidates[0];
  const pageIndex = selected?.manualSource?.pageIndex ?? selected?.source?.pageIndex ?? selected?.sourcePage;
  return { selected, page: (pageIndex ?? 0) + 1, linked: pageIndex !== undefined };
}
