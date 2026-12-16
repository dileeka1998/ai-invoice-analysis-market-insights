import { useEffect, useRef, useState } from 'react';
import { ApiError } from '../../../shared/api/client';
import { PRODUCT_NAME } from '../../../shared/ui/Brand';
import { getReview } from '../../review/api/review';
import type { InvoiceReview } from '../../review/api/review';
import { getJob, requestJobBrief } from '../api/jobs';
import type { JobBriefResponse, UploadDetail, UploadJob } from '../api/jobs';
import { ExtractionResult } from './ExtractionResult';
import { JobProgress } from './JobProgress';
import { UploadBrief } from './UploadBrief';
import { DetailIcon } from './DetailIcon';
import './upload-detail.css';

export function UploadDetailWorkspace({ detail, onClose, onReview, onSessionExpired }: {
  detail: UploadDetail;
  onClose: () => void;
  onReview: (job: UploadJob) => void;
  onSessionExpired: () => void;
}) {
  const [job, setJob] = useState(detail.job);
  const [overview, setOverview] = useState(detail.kind === 'brief');
  const [brief, setBrief] = useState<JobBriefResponse>();
  const [briefError, setBriefError] = useState(false);
  const [statusError, setStatusError] = useState(false);
  const [review, setReview] = useState<InvoiceReview | null>();
  const heading = useRef<HTMLHeadingElement>(null);
  const completed = job.status === 'completed';
  const title = overview ? 'Upload brief' : 'Invoice details';

  useEffect(() => {
    document.title = `${title} | ${PRODUCT_NAME}`;
    heading.current?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, [title]);

  // Track this job independently if it leaves the list's current status filter.
  useEffect(() => {
    if (job.status !== 'queued' && job.status !== 'processing') return;
    const abort = new AbortController();
    let timer: number;
    async function refresh() {
      try {
        const latest = await getJob(job.id, abort.signal);
        if (abort.signal.aborted) return;
        setJob(latest);
        setStatusError(false);
      } catch (error) {
        if (abort.signal.aborted) return;
        if (error instanceof ApiError && error.status === 401) return onSessionExpired();
        setStatusError(true);
        if (error instanceof ApiError && error.status === 404) return;
      }
      timer = window.setTimeout(refresh, 3000);
    }
    void refresh();
    return () => { abort.abort(); window.clearTimeout(timer); };
  }, [job.id, job.status, onSessionExpired]);

  useEffect(() => {
    if (!completed) return;
    const abort = new AbortController();
    getReview(job.id, abort.signal).then(setReview).catch(error => {
      if (abort.signal.aborted) return;
      if (error instanceof ApiError && error.status === 401) onSessionExpired();
      else setReview(null);
    });
    return () => abort.abort();
  }, [completed, job.id, onSessionExpired]);

  useEffect(() => {
    if (!overview || brief || briefError) return;
    const abort = new AbortController();
    const timer = window.setTimeout(() => {
      requestJobBrief(job.id, abort.signal).then(setBrief).catch(error => {
        if (abort.signal.aborted) return;
        if (error instanceof ApiError && error.status === 401) onSessionExpired();
        else setBriefError(true);
      });
    }, 0);
    return () => { abort.abort(); window.clearTimeout(timer); };
  }, [overview, brief, briefError, job.id, onSessionExpired]);

  const reviewProps = { review: review ?? undefined, awaitingReview: completed && review === undefined };
  return <main className="workspace-page upload-detail">
    <header className="upload-detail-header">
      <div className="detail-title">
        <button type="button" className="upload-back" onClick={onClose}><DetailIcon name="back" />Back to uploads</button>
        <h1 ref={heading} tabIndex={-1}>{title}</h1>
        <p><DetailIcon name="file" />{job.filename}</p>
      </div>
      {completed && <div className="upload-detail-actions">
        <button type="button" className="secondary" onClick={() => setOverview(!overview)}>
          <DetailIcon name={overview ? 'file' : 'brief'} />
          {overview ? 'View invoice details' : brief ? 'View upload brief' : 'Generate upload brief'}
        </button>
        <button type="button" className="primary" onClick={() => onReview(job)}><DetailIcon name="edit" />Review invoice</button>
      </div>}
    </header>
    {statusError && <p role="alert" className="error">Unable to refresh this job. Return to Uploads to check its status.</p>}
    {overview ? <>
      <JobProgress job={job} />
      {briefError ? <div role="alert" className="upload-card">
        <p>Unable to load the upload brief.</p>
        <button type="button" className="secondary" onClick={() => setBriefError(false)}>Retry brief</button>
      </div> : brief ? <UploadBrief job={job} brief={brief} {...reviewProps} />
        : <p role="status">Preparing upload brief…</p>}
    </> : <ExtractionResult job={job} onSessionExpired={onSessionExpired} {...reviewProps} />}
  </main>;
}
