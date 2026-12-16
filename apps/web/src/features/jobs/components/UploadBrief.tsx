import { Component, lazy, Suspense } from 'react';
import type { ReactNode } from 'react';
import type { JobBriefResponse, UploadJob } from '../api/jobs';
import type { InvoiceReview } from '../../review/api/review';
import { ReviewBriefSummary } from './ReviewBriefSummary';
import { StandardBrief } from './UploadBriefFacts';
import { DetailIcon } from './DetailIcon';

const JobBrief = lazy(() => import('../openui/JobBrief'));

class BriefBoundary extends Component<{ children: ReactNode; fallback: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

export function UploadBrief({ job, brief, review, awaitingReview }: {
  job: UploadJob;
  brief: JobBriefResponse;
  review?: InvoiceReview;
  awaitingReview: boolean;
}) {
  const context = { job, reviewStatus: review?.status };
  const fallback = <StandardBrief {...context} />;

  return <section className="job-brief" aria-label="Upload brief" data-complete={!!review}>
    {job.status === 'completed' && <ReviewBriefSummary review={review} awaitingReview={awaitingReview} />}
    <aside className="workspace-panel job-overview">
      <h2><DetailIcon name="layers" />Upload summary</h2>
      <BriefBoundary fallback={fallback}>
        <Suspense fallback={fallback}><JobBrief {...context} brief={brief} /></Suspense>
      </BriefBoundary>
    </aside>
  </section>;
}
