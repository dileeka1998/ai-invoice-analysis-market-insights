import { request } from '../../../shared/api/client';

export type JobStatus = 'queued' | 'processing' | 'completed' | 'failed' | 'timed_out';

export interface UploadJob {
  id: string;
  filename: string;
  mediaType: 'application/pdf' | 'image/png' | 'image/jpeg';
  byteLength: number;
  status: JobStatus;
  createdAt: string;
  failureReason: string | null;
}

export interface ExtractedField {
  id: string;
  label: string;
  printedLabel?: string;
  printedValue?: string;
  value: string;
  source: { pageIndex: number; bbox: [number, number, number, number] };
}

export interface ExtractedLineItem {
  id: number;
  fields: ExtractedField[];
  provenance?: 'pdf_text' | 'image_ocr_retry';
}

export interface ExtractedInvoice {
  jobId: string;
  pipeline?: 'ocr-rules' | 'layoutlmv3';
  pageCount: number;
  headerFields: ExtractedField[];
  lineItems: ExtractedLineItem[];
}

export function getExtraction(id: string, signal: AbortSignal) {
  return request<ExtractedInvoice>(`upload-jobs/${encodeURIComponent(id)}/extraction`, { signal });
}

export interface JobBriefResponse {
  response: string;
  source: 'local' | 'model';
}

export function getJobs(signal?: AbortSignal) {
  return request<UploadJob[]>('upload-jobs', { signal });
}

export function deleteUpload(id: string) {
  return request<void>(`upload-jobs/${encodeURIComponent(id)}`, { method: 'DELETE' });
}

export function uploadInvoice(file: File, key: string) {
  const body = new FormData();
  body.append('file', file);
  return request<UploadJob>('upload-jobs', {
    method: 'POST', headers: { 'Idempotency-Key': key }, body,
  });
}

export function requestJobBrief(id: string) {
  return request<JobBriefResponse>(`upload-jobs/${encodeURIComponent(id)}/brief`, { method: 'POST' });
}
