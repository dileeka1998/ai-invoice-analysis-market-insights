import type { ExtractedField, ExtractedLineItem } from '../../jobs/models/extracted-invoice';

export interface CustomFieldDefinition {
  id: string;
  printedLabel: string;
  scope: 'document' | 'line_item';
  section?: string;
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

export interface ReviewSnapshot {
  values: Record<string, string>;
  addedRows: number;
  customFields?: CustomFieldDefinition[];
  sourcePages?: Record<string, number>;
}

export interface ReviewRevision {
  revision: number;
  createdAt: string;
  changes: ReviewChange[];
}

export interface InvoiceReview {
  revision: number;
  pageCount: number;
  customFields: CustomFieldDefinition[];
  headerFields: ReviewField[];
  lineItems: (Pick<ExtractedLineItem, 'id' | 'provenance'> & { fields: ReviewField[] })[];
  history: ReviewRevision[];
}

export const MAX_MANUAL_ROWS = 100;
export const MAX_CUSTOM_FIELDS = 40;
