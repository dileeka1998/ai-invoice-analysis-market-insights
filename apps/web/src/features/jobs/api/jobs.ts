import { request } from '../../../shared/api/client';
import type { InvoiceReview } from '../../review/api/review';

export type Pipeline = 'ocr-rules' | 'layoutlmv3' | 'ensemble' | 'ensemble-plus';
export const pipelineNames: Record<Pipeline, string> = {
  'ocr-rules': 'OCR + rules', layoutlmv3: 'LayoutLMv3', ensemble: 'LayoutLMv3 + RoBERTa',
  'ensemble-plus': 'LayoutLMv3 + RoBERTa · Enhanced',
};
export interface Capabilities {
  pipelines: Pipeline[];
  defaultPipeline: Pipeline;
  canCompare: boolean;
}

export function getPipelines(signal: AbortSignal) {
  return request<Capabilities>('upload-jobs/pipelines', { signal });
}

export type JobStatus = 'queued' | 'processing' | 'completed' | 'failed' | 'timed_out';

export interface UploadJob {
  id: string;
  filename: string;
  pipeline?: Pipeline | null;
  compareMethods?: boolean;
  mediaType: 'application/pdf' | 'image/png' | 'image/jpeg';
  byteLength: number;
  status: JobStatus;
  reviewStatus?: InvoiceReview['status'] | null;
  createdAt: string;
  failureReason: string | null;
}

export interface ExtractedField {
  id: string;
  label: string;
  printedLabel?: string;
  printedValue?: string;
  confidence?: { value: number | null; score_type: 'probability' | 'heuristic' | 'logit' | 'unavailable' };
  value: string;
  source: { pageIndex: number; bbox: [number, number, number, number] };
}

export interface ExtractedLineItem {
  id: number;
  fields: ExtractedField[];
  provenance?: 'pdf_text' | 'image_ocr_retry' | 'ensemble_table';
}

export interface Metrics { elapsedMs: number; peakRssBytes: number }

export interface ExtractionSnapshot {
  tableRecovery?: 'recovered' | 'conflict' | 'unchanged' | 'unavailable' | 'total-mismatch';
  jobId: string;
  pipeline?: Pipeline;
  metrics?: Metrics;
  pageCount: number;
  headerFields: ExtractedField[];
  lineItems: ExtractedLineItem[];
}

export interface ExtractedInvoice extends ExtractionSnapshot {
  ocrMetrics?: Metrics;
  comparison?: ExtractionSnapshot[];
}

export function getExtraction(id: string, signal: AbortSignal) {
  return request<ExtractedInvoice>(`upload-jobs/${encodeURIComponent(id)}/extraction`, { signal });
}

export interface JobBriefResponse {
  response: string;
  source: 'local' | 'model';
}

export interface JobQuery {
  page: number;
  pageSize: number;
  search: string;
  status: JobStatus | '';
  reviewStatus: InvoiceReview['status'] | '';
  pipeline: Pipeline | '';
}

export interface JobPage {
  items: UploadJob[];
  total: number;
  hasActive: boolean;
}

export type UploadDetail = { job: UploadJob; kind: 'brief' | 'details' | 'review' };

export function getJobs(query: JobQuery, signal: AbortSignal) {
  const params = new URLSearchParams({ page: String(query.page), pageSize: String(query.pageSize) });
  if (query.search.trim()) params.set('search', query.search.trim());
  if (query.status) params.set('status', query.status);
  if (query.reviewStatus) params.set('reviewStatus', query.reviewStatus);
  if (query.pipeline) params.set('pipeline', query.pipeline);
  return request<JobPage>(`upload-jobs/page?${params}`, { signal });
}

export function getJob(id: string, signal: AbortSignal) {
  return request<UploadJob>(`upload-jobs/${encodeURIComponent(id)}`, { signal });
}

export function deleteUpload(id: string) {
  return request<void>(`upload-jobs/${encodeURIComponent(id)}`, { method: 'DELETE' });
}

export function uploadInvoice(file: File, key: string, pipeline: Pipeline, compare: boolean) {
  const body = new FormData();
  body.append('file', file);
  return request<UploadJob>('upload-jobs', {
    method: 'POST', headers: { 'Idempotency-Key': key, 'X-Extraction-Pipeline': pipeline,
      'X-Compare-Methods': String(compare) }, body,
  });
}

export function requestJobBrief(id: string, signal: AbortSignal) {
  return request<JobBriefResponse>(`upload-jobs/${encodeURIComponent(id)}/brief`, { method: 'POST', signal });
}
