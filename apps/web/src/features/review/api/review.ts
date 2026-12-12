import { request, requestResponse } from '../../../shared/api/client';
import type { ExtractedField } from '../../jobs/api/jobs';

export interface ReviewField {
  id: string;
  label: string;
  value: string;
  originalValue: string | null;
  source: ExtractedField['source'] | null;
  edited: boolean;
}

export interface ReviewChange {
  fieldId: string;
  label: string;
  rowId: number | null;
  before: string | null;
  after: string;
}

export interface InvoiceReview {
  revision: number;
  pageCount: number;
  headerFields: ReviewField[];
  lineItems: { id: number; fields: ReviewField[] }[];
  history: { revision: number; createdAt: string; changes: ReviewChange[] }[];
}

export interface NewReviewRow {
  description: string;
  quantity: string;
  unitPrice: string;
  amount: string;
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

export function saveReview(id: string, revision: number, edits: { fieldId: string; value: string }[], newRows: NewReviewRow[]) {
  return request<InvoiceReview>(reviewPath(id), {
    method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ revision, edits, newRows }),
  });
}
