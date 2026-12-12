import type { UploadJob } from '../api/jobs';

const jobStages = {
  queued: { value: 1, label: 'File stored. Waiting for extraction.' },
  processing: { value: 2, label: 'Extraction in progress.' },
} satisfies Record<'queued' | 'processing', { value: number; label: string }>;

export function JobProgress({ job }: { job: UploadJob }) {
  if (job.status === 'timed_out' && !job.failureReason) {
    return <span className="job-failure">Extraction exceeded its deadline.</span>;
  }
  if (job.status !== 'queued' && job.status !== 'processing') return null;

  const stage = jobStages[job.status];
  return <div className="job-progress">
    <progress max={3} value={stage.value} aria-label={`Job progress for ${job.filename}`}
      aria-valuetext={stage.label} />
    <span className="muted">{stage.label}</span>
  </div>;
}
