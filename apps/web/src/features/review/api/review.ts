import { ApiError, request, requestResponse } from '../../../shared/api/client';
import type { ExtractedField, ExtractedLineItem, ExtractionSnapshot } from '../../jobs/api/jobs';

export interface CustomFieldDefinition {
  id: string;
  printedLabel: string;
  scope: 'document' | 'line_item';
  section?: string;
}

export type SourceMark = ExtractedField['source'] & { regions?: ExtractedField['source']['bbox'][] };

export interface SourceCharacter {
  text: string;
  bbox: SourceMark['bbox'];
  line: number;
  word: number;
}

export interface ReviewValue {
  value: string;
  sourcePage?: number | null;
  manualSource?: SourceMark | null;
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
  manualSource?: SourceMark;
}

interface ReviewFieldChange {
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

type ReviewChange = ReviewFieldChange | { event: 'verified'; currencyUnresolved?: true } | { event: 'reopened' };

export interface InvoiceReview {
  tableRecovery?: ExtractionSnapshot['tableRecovery'];
  revision: number;
  status: 'extracted' | 'corrected' | 'verified';
  guidance?: { currencyUnresolved: boolean; grandTotalMissing: boolean; missingAnalysisFields?: string[] };
  verification: { revision: number; actorId: string; verifiedAt: string; currencyUnresolved?: true } | null;
  pageCount: number;
  customFields: CustomFieldDefinition[];
  headerFields: ReviewField[];
  lineItems: (Pick<ExtractedLineItem, 'id' | 'provenance'> & { fields: ReviewField[] })[];
  history: { revision: number; actorId: string; createdAt: string; changes: ReviewChange[] }[];
}

export type StandardRowValue = 'description' | 'quantity' | 'unitPrice' | 'amount';

export interface NewReviewRow {
  description: string;
  quantity: string;
  unitPrice: string;
  amount: string;
  sourcePage?: number | null;
  columns?: (ReviewValue & { definitionId: string })[];
  sourceMarks?: (SourceMark & { column: StandardRowValue })[];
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

export function getSourceCharacters(id: string, pageIndex: number, region: SourceMark['bbox'] | undefined, signal: AbortSignal) {
  const query = new URLSearchParams({ page: String(pageIndex) });
  if (region) query.set('region', region.join(','));
  return request<SourceCharacter[]>(`${reviewPath(id)}/source-text?${query}`, { signal });
}

export function saveReview(id: string, payload: {
  revision: number;
  edits: (ReviewValue & { fieldId: string })[];
  newRows: NewReviewRow[];
  customFields: CustomFieldDefinition[];
}) {
  return withAnalysisWarning('save', acknowledged => request<InvoiceReview>(reviewPath(id), {
    method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...payload, acknowledgeAnalysisWarnings: acknowledged }),
  }));
}

export function changeReviewStatus(id: string, action: 'verify' | 'reopen', revision: number) {
  const send = (acknowledged?: boolean) => request<InvoiceReview>(`${reviewPath(id)}/${action}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ revision,
      acknowledgeAnalysisWarnings: acknowledged, allowUnresolvedCurrency: acknowledged || undefined }),
  });
  return action === 'verify' ? withAnalysisWarning('verify', send) : send();
}

async function withAnalysisWarning(action: 'save' | 'verify', send: (acknowledged: boolean) => Promise<InvoiceReview>) {
  try {
    return await send(false);
  } catch (error) {
    if (!(error instanceof ApiError) || !['ANALYSIS_FIELDS_INCOMPLETE', 'CURRENCY_UNRESOLVED'].includes(error.code ?? '')) throw error;
    const missing = error.code === 'CURRENCY_UNRESOLVED' ? 'Still missing: Currency.' : error.message;
    if (window.confirm(`${missing}\n\nMissing values can limit answers and charts. Select OK to ${action} anyway, or Cancel to return to the invoice.`)) {
      return send(true);
    }
    return undefined;
  }
}
