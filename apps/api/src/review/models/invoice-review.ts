import type { ExtractedField, ExtractedLineItem, ExtractionSnapshot } from '../../jobs/models/extracted-invoice';

export interface CustomFieldDefinition {
  id: string;
  printedLabel: string;
  scope: 'document' | 'line_item';
  section?: string;
}

export type SourceMark = ExtractedField['source'] & { regions?: ExtractedField['source']['bbox'][] };
export const standardRowValues = ['description', 'quantity', 'unitPrice', 'amount'] as const;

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
  manualSource?: SourceMark;
}

export interface ReviewFieldChange {
  fieldId: string;
  label: string;
  printedLabel?: string;
  rowId: number | null;
  before: string | null;
  after: string;
  event?: 'field_added' | 'column_added';
  beforePage?: number | null;
  afterPage?: number | null;
  beforeManualSource?: SourceMark | null;
  afterManualSource?: SourceMark | null;
}

export type ReviewStatus = 'extracted' | 'corrected' | 'verified';
export type ReviewChange = ReviewFieldChange | { event: 'verified'; currencyUnresolved?: true } | { event: 'reopened' };

export interface ReviewSnapshot {
  values: Record<string, string>;
  addedRows: number;
  customFields?: CustomFieldDefinition[];
  sourcePages?: Record<string, number>;
  manualSources?: Record<string, SourceMark>;
  status?: 'corrected' | 'verified';
  currencyUnresolved?: true;
}

export interface ReviewRevision {
  revision: number;
  actorId: string;
  createdAt: string;
  changes: ReviewChange[];
}

export interface InvoiceReview {
  tableRecovery?: ExtractionSnapshot['tableRecovery'];
  revision: number;
  status: ReviewStatus;
  guidance: { currencyUnresolved: boolean; grandTotalMissing: boolean; missingAnalysisFields: string[] };
  verification: { revision: number; actorId: string; verifiedAt: string; currencyUnresolved?: true } | null;
  pageCount: number;
  customFields: CustomFieldDefinition[];
  headerFields: ReviewField[];
  lineItems: (Pick<ExtractedLineItem, 'id' | 'provenance'> & { fields: ReviewField[] })[];
  history: ReviewRevision[];
}

export const MAX_MANUAL_ROWS = 100;
export const MAX_CUSTOM_FIELDS = 40;
