import { UploadJob } from '../models/upload-job';

export function toPublicJob(job: UploadJob, now = new Date()) {
  const timedOut = job.status === 'processing' && job.processingDeadlineAt !== null && job.processingDeadlineAt <= now;
  return {
    id: job.id, filename: job.filename, mediaType: job.mediaType, byteLength: job.byteLength,
    pipeline: job.pipeline, compareMethods: job.compareMethods,
    status: timedOut ? 'timed_out' as const : job.status,
    createdAt: job.createdAt.toISOString(),
    failureReason: timedOut ? 'Processing exceeded its deadline.' : job.failureReason,
  };
}

export type PublicJob = ReturnType<typeof toPublicJob>;
