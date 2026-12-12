export type MediaType = 'application/pdf' | 'image/png' | 'image/jpeg';
export type JobStatus = 'queued' | 'processing' | 'completed' | 'failed';

export interface UploadJob {
  id: string;
  ownerId: string;
  idempotencyKey: string;
  filename: string;
  mediaType: MediaType;
  byteLength: number;
  sha256: string;
  status: JobStatus;
  createdAt: Date;
  processingDeadlineAt: Date | null;
  failureReason: string | null;
}

export interface NewUploadJob extends UploadJob {
  content: Buffer;
}
