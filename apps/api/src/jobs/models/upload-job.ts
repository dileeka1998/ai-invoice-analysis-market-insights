import type { ReviewStatus } from '../../review/models/invoice-review';

export type Pipeline = 'ocr-rules' | 'layoutlmv3' | 'ensemble' | 'ensemble-plus';
export type MediaType = 'application/pdf' | 'image/png' | 'image/jpeg';
export type JobStatus = 'queued' | 'processing' | 'completed' | 'failed';

export interface UploadJob {
  id: string;
  ownerId: string;
  idempotencyKey: string;
  pipeline: Pipeline | null;
  compareMethods: boolean;
  filename: string;
  mediaType: MediaType;
  byteLength: number;
  sha256: string;
  status: JobStatus;
  reviewStatus?: ReviewStatus | null;
  createdAt: Date;
  processingDeadlineAt: Date | null;
  failureReason: string | null;
}

export interface NewUploadJob extends UploadJob {
  content: Buffer;
}
