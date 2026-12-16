import type { InvoiceReview } from '../../review/api/review';
import { pipelineNames } from '../api/jobs';
import type { UploadJob } from '../api/jobs';
import { formatFileSize, nextStep, statusLabels } from '../utils/job-status';
import { DetailIcon } from './DetailIcon';

export interface UploadBriefContext {
  job: UploadJob;
  reviewStatus?: InvoiceReview['status'];
}

const uploadedAt = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });

export function UploadBriefFact({ name, job, reviewStatus }: UploadBriefContext & { name: 'Status' | 'File' | 'Next step' }) {
  if (name === 'Status') {
    const failed = job.status === 'failed' || job.status === 'timed_out';
    return <div className="brief-fact" data-status={job.status}>
      <DetailIcon name={failed ? 'alert' : job.status === 'completed' ? 'check' : 'clock'} />
      <div><h3>Processing status</h3><strong>{statusLabels[job.status]}</strong>
        {job.pipeline && <p>{pipelineNames[job.pipeline]}</p>}</div>
    </div>;
  }
  if (name === 'File') return <div className="brief-fact">
    <DetailIcon name="file" />
    <div><h3>Source file</h3><strong>{job.filename}</strong>
      <p>{formatFileSize(job.byteLength)} · <time dateTime={job.createdAt}>{uploadedAt.format(new Date(job.createdAt))}</time></p></div>
  </div>;

  const step = reviewStatus === 'verified' ? 'Review is complete.'
    : reviewStatus === 'corrected' ? 'Verify your saved corrections in Review invoice.' : nextStep(job);
  return <div className="brief-fact">
    <DetailIcon name="arrow" /><div><h3>Next step</h3><p>{step}</p></div>
  </div>;
}

export function StandardBrief(context: UploadBriefContext) {
  return <>
    <div className="job-brief-content">
      <UploadBriefFact name="Status" {...context} />
      <UploadBriefFact name="File" {...context} />
      <UploadBriefFact name="Next step" {...context} />
    </div>
    <small className="layout-origin">Standard layout</small>
  </>;
}
