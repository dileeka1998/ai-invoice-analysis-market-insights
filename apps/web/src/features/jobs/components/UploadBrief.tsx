import { Component, lazy, Suspense, useEffect, useRef } from 'react';
import type { ReactNode } from 'react';
import type { JobBriefResponse, UploadJob } from '../api/jobs';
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

export function UploadBrief({ job, brief }: { job: UploadJob; brief: JobBriefResponse }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { heading.current?.focus(); }, []);
  const fallback = <StandardBrief job={job} />;

  return <section className="job-brief" aria-label="Upload brief">
    <h2 ref={heading} tabIndex={-1}>Upload brief</h2>
    <BriefBoundary fallback={fallback}>
      <Suspense fallback={fallback}><JobBrief job={job} brief={brief} /></Suspense>
    </BriefBoundary>
  </section>;
}
