import type { Pipeline } from './upload-job';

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
  provenance?: 'pdf_text' | 'image_ocr_retry';
}

export interface Metrics { elapsedMs: number; peakRssBytes: number }

export interface ExtractionSnapshot {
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
