import type { ExtractedField } from '../../jobs/models/extracted-invoice';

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

export interface ReviewSnapshot {
  values: Record<string, string>;
  addedRows: number;
}

export interface ReviewRevision {
  revision: number;
  createdAt: string;
  changes: ReviewChange[];
}

export interface InvoiceReview {
  revision: number;
  pageCount: number;
  headerFields: ReviewField[];
  lineItems: { id: number; fields: ReviewField[] }[];
  history: ReviewRevision[];
}

export const MAX_MANUAL_ROWS = 100;
