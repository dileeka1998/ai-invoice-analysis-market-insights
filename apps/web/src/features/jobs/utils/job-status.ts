import type { JobStatus, UploadJob } from '../api/jobs';
import type { InvoiceReview } from '../../review/api/review';

export const reviewLabels: Record<InvoiceReview['status'], string> = {
  extracted: 'Awaiting review', corrected: 'Corrections saved', verified: 'Verified',
};

export const statusLabels: Record<JobStatus, string> = {
  queued: 'Queued',
  processing: 'Processing',
  completed: 'Completed',
  failed: 'Failed',
  timed_out: 'Timed out',
};

export function nextStep(job: UploadJob): string {
  switch (job.status) {
    case 'queued': return 'The file is stored. Extraction will start once a worker is available.';
    case 'processing': return 'Extraction is in progress. Job status refreshes automatically.';
    case 'completed': return 'Check the extracted fields and line items in Review invoice.';
    case 'failed': return job.failureReason ?? 'Processing failed.';
    case 'timed_out': return job.failureReason ?? 'Processing exceeded its deadline.';
  }
}

const shortNumber = new Intl.NumberFormat('en-LK', { maximumFractionDigits: 1 });

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${shortNumber.format(bytes / 1024)} KiB`;
  return `${shortNumber.format(bytes / 1024 ** 2)} MiB`;
}
