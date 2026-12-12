import { request, requestResponse } from '../../../shared/api/client';
import type { ExtractedField, ExtractedLineItem } from '../../jobs/api/jobs';

export interface CustomFieldDefinition {
  id: string;
  printedLabel: string;
  scope: 'document' | 'line_item';
  section?: string;
}

export interface ReviewValue {
  value: string;
  sourcePage?: number | null;
}

export interface ReviewField {
  id: string;
  label: string;
  printedLabel?: string;
  value: string;
  originalValue: string | null;
  source: ExtractedField['source'] | null;
  edited: boolean;
  custom?: CustomFieldDefinition;
  sourcePage?: number;
}

export interface ReviewChange {
  fieldId: string;
  label: string;
  printedLabel?: string;
  rowId: number | null;
  before: string | null;
  after: string;
  event?: 'field_added' | 'column_added';
  beforePage?: number | null;
  afterPage?: number | null;
}

export interface InvoiceReview {
  revision: number;
  pageCount: number;
  customFields: CustomFieldDefinition[];
  headerFields: ReviewField[];
  lineItems: (Pick<ExtractedLineItem, 'id' | 'provenance'> & { fields: ReviewField[] })[];
  history: { revision: number; createdAt: string; changes: ReviewChange[] }[];
}

export interface NewReviewRow {
  description: string;
  quantity: string;
  unitPrice: string;
  amount: string;
  columns?: (ReviewValue & { definitionId: string })[];
}

function reviewPath(id: string) {
  return `upload-jobs/${encodeURIComponent(id)}/review`;
}

export function getReview(id: string, signal: AbortSignal) {
  return request<InvoiceReview>(reviewPath(id), { signal });
}

export async function getSource(id: string, signal: AbortSignal) {
  const response = await requestResponse(`${reviewPath(id)}/source`, { signal });
  return response.blob();
}

export function saveReview(id: string, payload: {
  revision: number;
  edits: (ReviewValue & { fieldId: string })[];
  newRows: NewReviewRow[];
  customFields: CustomFieldDefinition[];
}) {
  return request<InvoiceReview>(reviewPath(id), {
    method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}
