export interface ExtractedField {
  id: string;
  label: string;
  value: string;
  source: { pageIndex: number; bbox: [number, number, number, number] };
}

export interface ExtractedInvoice {
  jobId: string;
  pageCount: number;
  headerFields: ExtractedField[];
  lineItems: { id: number; fields: ExtractedField[] }[];
}
