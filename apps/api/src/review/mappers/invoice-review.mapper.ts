import type { ExtractedField, ExtractedInvoice } from '../../jobs/models/extracted-invoice';
import type { InvoiceReview, ReviewField, ReviewRevision, ReviewSnapshot } from '../models/invoice-review';

const headerLabels = [
  'document_id', 'vendor_name', 'date_issue', 'amount_total_gross', 'amount_due', 'currency_code_amount_due',
];
const rowLabels = ['line_item_description', 'line_item_quantity', 'line_item_unit_price_gross', 'line_item_amount_gross'];

export function toInvoiceReview(
  extracted: ExtractedInvoice, snapshot: ReviewSnapshot, history: ReviewRevision[],
): InvoiceReview {
  function fields(original: ExtractedField[], labels: string[], missingId: (label: string) => string): ReviewField[] {
    const missing = labels.filter(label => !original.some(field => field.label === label));
    const entries = [
      ...original.map(field => ({ ...field, originalValue: field.value })),
      ...missing.map(label => ({ id: missingId(label), label, source: null, originalValue: null })),
    ];
    return entries.map(field => ({
      id: field.id, label: field.label, source: field.source, originalValue: field.originalValue,
      value: snapshot.values[field.id] ?? field.originalValue ?? '',
      edited: Object.hasOwn(snapshot.values, field.id),
    }));
  }

  const firstManualId = extracted.lineItems.reduce((max, row) => Math.max(max, row.id + 1), 0);
  const manual = Array.from({ length: snapshot.addedRows }, (_, index) => ({
    id: firstManualId + index, fields: [] as ExtractedField[],
  }));
  return {
    revision: history[0]?.revision ?? 0, pageCount: extracted.pageCount, history,
    headerFields: fields(extracted.headerFields, headerLabels, label => `manual-header-${label}`),
    lineItems: [...extracted.lineItems, ...manual].map(row => ({
      id: row.id, fields: fields(row.fields, rowLabels, label => `manual-row-${row.id}-${label}`),
    })),
  };
}
