import { Component, lazy, Suspense, useEffect, useRef } from 'react';
import type { ReactNode } from 'react';
import type { JobBriefResponse, UploadJob } from '../api/jobs';
import type { InvoiceReview } from '../../review/api/review';
import { ReviewBriefSummary } from './ReviewBriefSummary';
import { StandardBrief } from './UploadBriefFacts';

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
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { heading.current?.focus(); }, []);
  const context = { job, reviewStatus: review?.status };
  const fallback = <StandardBrief {...context} />;

  return <section className="job-brief" aria-label="Upload brief">
    <h2 ref={heading} tabIndex={-1}>Upload brief</h2>
    <BriefBoundary fallback={fallback}>
      <Suspense fallback={fallback}><JobBrief {...context} brief={brief} /></Suspense>
    </BriefBoundary>
    {job.status === 'completed' && <ReviewBriefSummary review={review} awaitingReview={awaitingReview} />}
  </section>;
}
