import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { ApiError } from '../../../shared/api/client';
import { PRODUCT_NAME } from '../../../shared/ui/Brand';
import { getJobs, requestJobBrief, uploadInvoice } from '../api/jobs';
import type { JobBriefResponse, UploadJob } from '../api/jobs';
import { formatFileSize, statusLabels } from '../utils/job-status';
import { ExtractionResult } from './ExtractionResult';
import { JobProgress } from './JobProgress';
import './uploads.css';

const InvoiceReviewWorkspace = lazy(() => import('../../review/components/InvoiceReviewWorkspace'));
const JobBrief = lazy(() => import('../openui/JobBrief'));
const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

export function UploadWorkspace({ onSessionExpired, onReviewDirty, reviewJob, onReviewChange }: {
  onSessionExpired: () => void;
  onReviewDirty: (dirty: boolean) => void;
  reviewJob?: UploadJob;
  onReviewChange: (job?: UploadJob) => void;
}) {
  const [jobs, setJobs] = useState<UploadJob[]>();
  const [file, setFile] = useState<{ value: File; key: string }>();
  const [selectedId, setSelectedId] = useState<string>();
  const [brief, setBrief] = useState<JobBriefResponse>();
  const [busy, setBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState('');
  const heading = useRef<HTMLHeadingElement>(null);
  const selected = jobs?.find(job => job.id === selectedId);
  const hasActiveJobs = jobs?.some(job => job.status === 'queued' || job.status === 'processing');
  const updating = loading || busy || refreshing || generating;

  useEffect(() => {
    if (reviewJob) return;
    document.title = `Uploads | ${PRODUCT_NAME}`;
    heading.current?.focus();
  }, [reviewJob]);

  useEffect(() => {
    const abort = new AbortController();
    getJobs(abort.signal).then(setJobs).catch(failure => {
      if (abort.signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else setError('Unable to load upload jobs. Try refreshing.');
    }).finally(() => {
      if (!abort.signal.aborted) setLoading(false);
    });
    return () => abort.abort();
  }, [onSessionExpired]);

  useEffect(() => {
    if (!hasActiveJobs || updating || reviewJob) return;
    const abort = new AbortController();
    let timer: ReturnType<typeof setTimeout>;

    async function poll() {
      try {
        const current = await getJobs(abort.signal);
        if (!abort.signal.aborted) setJobs(current);
      } catch (failure) {
        if (abort.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) {
          onSessionExpired();
          return;
        }
        // Keep the last displayed status while waiting for the API to recover.
      }
      if (!abort.signal.aborted) timer = setTimeout(poll, 3000);
    }

    timer = setTimeout(poll, 3000);
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [hasActiveJobs, updating, reviewJob, onSessionExpired]);

  function reportFailure(failure: unknown, fallback: string) {
    if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
    else setError(failure instanceof ApiError ? failure.message : fallback);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || loading || busy || refreshing || generating) return;
    if (file.value.size > MAX_UPLOAD_BYTES) {
      setError('Choose a file of 10 MiB or less.');
      return;
    }
    const form = event.currentTarget;
    setBusy(true);
    setError('');
    try {
      const job = await uploadInvoice(file.value, file.key);
      setJobs(current => [job, ...(current ?? []).filter(item => item.id !== job.id)].slice(0, 50));
      setSelectedId(job.id);
      setBrief(undefined);
      setFile(undefined);
      form.reset();
    } catch (failure) {
      reportFailure(failure, 'Unable to upload. Submit again to retry the same request.');
    } finally {
      setBusy(false);
    }
  }

  async function refresh() {
    setRefreshing(true);
    setError('');
    try {
      setJobs(await getJobs());
    } catch (failure) {
      reportFailure(failure, 'Unable to refresh job statuses.');
    } finally {
      setRefreshing(false);
    }
  }

  async function generateBrief(job: UploadJob) {
    setGenerating(true);
    setError('');
    setBrief(undefined);
    try {
      setBrief(await requestJobBrief(job.id));
    } catch (failure) {
      reportFailure(failure, 'Unable to show the upload brief.');
    } finally {
      setGenerating(false);
    }
  }

  function select(job: UploadJob) {
    setSelectedId(job.id);
    setBrief(undefined);
  }

  if (reviewJob) return <Suspense fallback={<p role="status">Opening invoice review…</p>}>
    <InvoiceReviewWorkspace key={reviewJob.id} job={reviewJob} onSessionExpired={onSessionExpired}
      onClose={() => onReviewChange()} onDirtyChange={onReviewDirty} />
  </Suspense>;

  return <main className="content upload-workspace">
    <h1 ref={heading} tabIndex={-1}>Uploads</h1>
    <form className="upload-card" onSubmit={submit} aria-busy={busy}>
      <h2>Upload an invoice</h2>
      <label htmlFor="invoice-file">Invoice file</label>
      <p id="invoice-file-hint">PDF, scanned PNG, or phone-photo JPEG. Maximum 10 MiB.</p>
      <input id="invoice-file" type="file" accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
        aria-describedby="invoice-file-hint" required disabled={busy}
        onChange={event => {
          const value = event.currentTarget.files?.[0];
          setFile(value ? { value, key: crypto.randomUUID() } : undefined);
          setError('');
        }} />
      <button className="primary" type="submit" disabled={updating}>Upload and queue</button>
      {busy && <progress aria-label="Uploading invoice" />}
    </form>
    {error && <p className="error" role="alert">{error}</p>}
    <p role="status" className="upload-status">{selected && `${selected.filename}: ${statusLabels[selected.status]}.`}</p>
    <section className="upload-card" aria-labelledby="upload-jobs">
      <div className="upload-section-header">
        <h2 id="upload-jobs">Upload jobs</h2>
        <button type="button" className="secondary" onClick={refresh} disabled={updating}>
          {refreshing ? 'Refreshing…' : 'Refresh jobs'}
        </button>
      </div>
      {jobs === undefined && !error && <p>Loading upload jobs…</p>}
      {jobs?.length === 0 && <p>No uploads yet.</p>}
      {jobs && jobs.length > 0 && <ul className="upload-list">
        {jobs.map(job => <li key={job.id}>
          <button className="invoice-link" type="button" aria-pressed={selectedId === job.id}
            disabled={generating || busy} onClick={() => select(job)}>{job.filename}</button>
          <span className="muted">{formatFileSize(job.byteLength)}</span>
          <strong className="job-status">{statusLabels[job.status]}</strong>
          <JobProgress job={job} />
          {job.failureReason && <span className="job-failure">{job.failureReason}</span>}
        </li>)}
      </ul>}
      {selected?.status === 'completed' && <button type="button" className="primary"
        disabled={updating} onClick={() => onReviewChange(selected)}>Review invoice</button>}
      {selected && <button type="button" className="secondary" disabled={updating} onClick={() => generateBrief(selected)}>
        {generating ? 'Preparing brief…' : 'Generate upload brief'}
      </button>}
    </section>
    {selected?.status === 'completed' && <ExtractionResult key={selected.id} job={selected}
      onSessionExpired={onSessionExpired} />}
    {selected && brief && <Suspense fallback={<p role="status">Loading upload brief…</p>}>
      <JobBrief key={selected.id} job={selected} brief={brief} />
    </Suspense>}
  </main>;
}
