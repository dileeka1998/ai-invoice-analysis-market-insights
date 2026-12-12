import type { UploadJob } from '../api/jobs';
import { formatFileSize, nextStep, statusLabels } from '../utils/job-status';

const facts = {
  Status: (job: UploadJob) => statusLabels[job.status],
  File: (job: UploadJob) => `${job.filename} · ${formatFileSize(job.byteLength)}`,
  'Next step': nextStep,
};

export function UploadBriefFact({ name, job }: { name: keyof typeof facts; job: UploadJob }) {
  return <div><h3>{name}</h3><p>{facts[name](job)}</p></div>;
}

export function StandardBrief({ job }: { job: UploadJob }) {
  return <>
    <p className="muted">Standard layout</p>
    <div className="job-brief-content">
      <UploadBriefFact name="Status" job={job} />
      <UploadBriefFact name="File" job={job} />
      <UploadBriefFact name="Next step" job={job} />
    </div>
  </>;
}
