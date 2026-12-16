import type { ExtractedField, ExtractedInvoice } from '../../jobs/models/extracted-invoice';
import type { CustomFieldDefinition, InvoiceReview, ReviewField, ReviewRevision, ReviewSnapshot } from '../models/invoice-review';
import { isGrandTotal, isInvoiceCurrency, reviewGuidance } from '../utils/verification';

const headerLabels = [
  'vendor_name', 'date_issue', 'amount_total_gross', 'invoice_currency', 'terms_and_conditions',
  'document_id', 'amount_due', 'currency_code_amount_due',
];
const visibleHeaderLabels = headerLabels.slice(0, 5);
export const rowLabels = ['line_item_description', 'line_item_quantity', 'line_item_unit_price_gross', 'line_item_amount_gross'];

export function customFieldId(id: string, rowId?: number) {
  return rowId === undefined ? `custom-${id}` : `custom-${id}-row-${rowId}`;
}

export function toInvoiceReview(
  extracted: ExtractedInvoice, snapshot: ReviewSnapshot, history: ReviewRevision[], includeEditableDefaults = false,
): InvoiceReview {
  const customFields = snapshot.customFields ?? [];
  const sourcePages = snapshot.sourcePages ?? {};
  const manualSources = snapshot.manualSources ?? {};
  const documentFields = customFields.filter(field => field.scope === 'document');
  const columns = customFields.filter(field => field.scope === 'line_item');

  function customEntries(definitions: CustomFieldDefinition[], rowId?: number): ReviewField[] {
    return definitions.map(custom => {
      const id = customFieldId(custom.id, rowId);
      return {
        id, custom, label: custom.printedLabel, source: null, originalValue: null,
        value: snapshot.values[id] ?? '', edited: Object.hasOwn(snapshot.values, id),
        sourcePage: sourcePages[id], manualSource: manualSources[id],
      };
    });
  }

  function fields(original: ExtractedField[], labels: string[], missingId: (label: string) => string,
    shown: string[], represented: string[] = []): ReviewField[] {
    const manual = labels.filter(label => !original.some(field => field.label === label))
      .map(label => ({ id: missingId(label), label, printedLabel: undefined, source: null, originalValue: null }))
      .filter(({ id, label }) => includeEditableDefaults || Object.hasOwn(snapshot.values, id) || Object.hasOwn(sourcePages, id)
        || Object.hasOwn(manualSources, id)
        || (shown.includes(label) && !represented.includes(label)));

    const entries = [
      ...original.map(field => ({ ...field, originalValue: field.printedValue ?? field.value })),
      ...manual,
    ];
    return entries.map(field => ({
      id: field.id, label: field.label, printedLabel: field.printedLabel,
      source: field.source, originalValue: field.originalValue,
      value: snapshot.values[field.id] ?? field.originalValue ?? '',
      edited: Object.hasOwn(snapshot.values, field.id),
      sourcePage: sourcePages[field.id], manualSource: manualSources[field.id],
    }));
  }

  const firstManualId = extracted.lineItems.reduce((max, row) => Math.max(max, row.id + 1), 0);
  const manual: ExtractedInvoice['lineItems'] = Array.from({ length: snapshot.addedRows }, (_, index) => ({
    id: firstManualId + index, fields: [] as ExtractedField[],
  }));
  const latest = history[0];
  const status = snapshot.status ?? (latest ? 'corrected' : 'extracted');
  const manualDocumentFields = customEntries(documentFields);
  const present = [...extracted.headerFields, ...manualDocumentFields];
  const represented = [present.some(isGrandTotal) ? 'amount_total_gross' : '',
    present.some(isInvoiceCurrency) ? 'invoice_currency' : '',
    present.some(field => /^(?:printed_)?terms(?:\s+(?:and|&)\s+|_and_)conditions\s*[:=]?$/i.test(field.label.trim()))
      ? 'terms_and_conditions' : ''];
  const headerFields = [...fields(extracted.headerFields, headerLabels, label => `manual-header-${label}`,
    visibleHeaderLabels, represented), ...manualDocumentFields];
  const lineItems = [...extracted.lineItems, ...manual].map(row => ({
    id: row.id, ...(row.provenance ? { provenance: row.provenance } : {}), fields: [
      ...fields(row.fields, rowLabels, label => `manual-row-${row.id}-${label}`, rowLabels),
      ...customEntries(columns, row.id),
    ],
  }));
  return {
    ...(extracted.tableRecovery && { tableRecovery: extracted.tableRecovery }),
    revision: latest?.revision ?? 0, status,
    guidance: reviewGuidance(headerFields, lineItems),
    verification: status === 'verified' && latest
      ? { revision: latest.revision, actorId: latest.actorId, verifiedAt: latest.createdAt,
          ...(snapshot.currencyUnresolved ? { currencyUnresolved: true } : {}) } : null,
    pageCount: extracted.pageCount, history, customFields, headerFields, lineItems,
  };
}
