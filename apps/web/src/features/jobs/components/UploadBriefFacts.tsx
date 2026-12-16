import type { InvoiceReview } from '../../review/api/review';
import type { UploadJob } from '../api/jobs';
import { formatFileSize, nextStep, statusLabels } from '../utils/job-status';

export interface UploadBriefContext {
  job: UploadJob;
  reviewStatus?: InvoiceReview['status'];
}

const facts = {
  Status: (job: UploadJob) => statusLabels[job.status],
  File: (job: UploadJob) => `${job.filename} · ${formatFileSize(job.byteLength)}`,
  'Next step': nextStep,
};

export function UploadBriefFact({ name, job, reviewStatus }: UploadBriefContext & { name: keyof typeof facts }) {
  const value = name === 'Next step' && reviewStatus === 'verified' ? 'Review is complete.'
    : name === 'Next step' && reviewStatus === 'corrected' ? 'Open Review invoice to verify the saved changes.'
    : facts[name](job);
  return <div><h3>{name}</h3><p>{value}</p></div>;
}

export function StandardBrief(context: UploadBriefContext) {
  return <>
    <p className="muted">Standard layout</p>
    <div className="job-brief-content">
      <UploadBriefFact name="Status" {...context} />
      <UploadBriefFact name="File" {...context} />
      <UploadBriefFact name="Next step" {...context} />
    </div>
  </>;
}
