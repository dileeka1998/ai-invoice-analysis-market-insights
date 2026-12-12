import type { UploadJob } from '../api/jobs';

const jobStages = {
  queued: { value: 1, label: 'File stored. Waiting for extraction.' },
  processing: { value: 2, label: 'Extraction in progress.' },
  completed: { value: 3, label: 'Extraction complete.' },
  failed: { value: 1, label: 'Extraction stopped.' },
  timed_out: { value: 1, label: 'Extraction exceeded its deadline.' },
} satisfies Record<UploadJob['status'], { value: number; label: string }>;

export function JobProgress({ job }: { job: UploadJob }) {
  const stage = jobStages[job.status];
  return <div className="job-progress" data-status={job.status}>
    <progress max={3} value={stage.value} aria-label={`Job progress for ${job.filename}`}
      aria-valuetext={stage.label} />
    <span className="muted">{stage.label}</span>
  </div>;
}
