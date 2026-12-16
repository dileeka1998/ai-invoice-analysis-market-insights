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
