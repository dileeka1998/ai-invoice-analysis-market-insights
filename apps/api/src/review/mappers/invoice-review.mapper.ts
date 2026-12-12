import type { ExtractedField, ExtractedInvoice } from '../../jobs/models/extracted-invoice';
import type { CustomFieldDefinition, InvoiceReview, ReviewField, ReviewRevision, ReviewSnapshot } from '../models/invoice-review';

const headerLabels = [
  'document_id', 'vendor_name', 'date_issue', 'amount_total_gross', 'amount_due', 'currency_code_amount_due',
];
export const rowLabels = ['line_item_description', 'line_item_quantity', 'line_item_unit_price_gross', 'line_item_amount_gross'];

export function customFieldId(id: string, rowId?: number) {
  return rowId === undefined ? `custom-${id}` : `custom-${id}-row-${rowId}`;
}

export function toInvoiceReview(
  extracted: ExtractedInvoice, snapshot: ReviewSnapshot, history: ReviewRevision[], includeEditableDefaults = false,
): InvoiceReview {
  const customFields = snapshot.customFields ?? [];
  const sourcePages = snapshot.sourcePages ?? {};
  const documentFields = customFields.filter(field => field.scope === 'document');
  const columns = customFields.filter(field => field.scope === 'line_item');

  function customEntries(definitions: CustomFieldDefinition[], rowId?: number): ReviewField[] {
    return definitions.map(custom => {
      const id = customFieldId(custom.id, rowId);
      return {
        id, custom, label: custom.printedLabel, source: null, originalValue: null,
        value: snapshot.values[id] ?? '', edited: Object.hasOwn(snapshot.values, id),
        sourcePage: sourcePages[id],
      };
    });
  }

  function fields(original: ExtractedField[], labels: string[], missingId: (label: string) => string): ReviewField[] {
    const manual = labels.filter(label => !original.some(field => field.label === label))
      .map(label => ({ id: missingId(label), label, printedLabel: undefined, source: null, originalValue: null }))
      .filter(({ id }) => includeEditableDefaults || Object.hasOwn(snapshot.values, id) || Object.hasOwn(sourcePages, id));

    const entries = [
      ...original.map(field => ({ ...field, originalValue: field.printedValue ?? field.value })),
      ...manual,
    ];
    return entries.map(field => ({
      id: field.id, label: field.label, printedLabel: field.printedLabel,
      source: field.source, originalValue: field.originalValue,
      value: snapshot.values[field.id] ?? field.originalValue ?? '',
      edited: Object.hasOwn(snapshot.values, field.id),
      sourcePage: sourcePages[field.id],
    }));
  }

  const firstManualId = extracted.lineItems.reduce((max, row) => Math.max(max, row.id + 1), 0);
  const manual: ExtractedInvoice['lineItems'] = Array.from({ length: snapshot.addedRows }, (_, index) => ({
    id: firstManualId + index, fields: [] as ExtractedField[],
  }));
  return {
    revision: history[0]?.revision ?? 0, pageCount: extracted.pageCount, history, customFields,
    headerFields: [
      ...fields(extracted.headerFields, headerLabels, label => `manual-header-${label}`),
      ...customEntries(documentFields),
    ],
    lineItems: [...extracted.lineItems, ...manual].map(row => ({
      id: row.id, ...(row.provenance ? { provenance: row.provenance } : {}), fields: [
        ...fields(row.fields, rowLabels, label => `manual-row-${row.id}-${label}`),
        ...customEntries(columns, row.id),
      ],
    })),
  };
}
