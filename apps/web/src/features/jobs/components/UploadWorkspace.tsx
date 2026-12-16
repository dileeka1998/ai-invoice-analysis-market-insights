import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { ApiError } from '../../../shared/api/client';
import { getReview } from '../../review/api/review';
import type { InvoiceReview } from '../../review/api/review';
import { PRODUCT_NAME } from '../../../shared/ui/Brand';
import { deleteUpload, getJobs, getPipelines, pipelineNames, requestJobBrief, uploadInvoice } from '../api/jobs';
import type { Capabilities, JobBriefResponse, Pipeline, UploadJob } from '../api/jobs';
import { formatFileSize, statusLabels } from '../utils/job-status';
import { ExtractionResult } from './ExtractionResult';
import { JobProgress } from './JobProgress';
import { UploadBrief } from './UploadBrief';
import './uploads.css';

const InvoiceReviewWorkspace = lazy(() => import('../../review/components/InvoiceReviewWorkspace'));
const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

export function UploadWorkspace({ onSessionExpired, onReviewDirty, reviewJob, onReviewChange }: {
  onSessionExpired: () => void;
  onReviewDirty: (dirty: boolean) => void;
  reviewJob?: UploadJob;
  onReviewChange: (job?: UploadJob) => void;
}) {
  const [jobs, setJobs] = useState<UploadJob[]>();
  const [file, setFile] = useState<{ value: File; key: string }>();
  const [capabilities, setCapabilities] = useState<Capabilities>();
  const [pipeline, setPipeline] = useState<Pipeline>();
  const [compare, setCompare] = useState(false);
  const [optionsAttempt, setOptionsAttempt] = useState(0);
  const [optionsError, setOptionsError] = useState(false);

  useEffect(() => {
    const abort = new AbortController();
    getPipelines(abort.signal).then(options => {
      if (abort.signal.aborted) return;
      setCapabilities(options);
      setPipeline(options.defaultPipeline);
    }).catch(failure => {
      if (abort.signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else setOptionsError(true);
    });
    return () => abort.abort();
  }, [optionsAttempt, onSessionExpired]);

  function changeOptions(next: Pipeline, compareAll: boolean) {
    setPipeline(next);
    setCompare(compareAll);
    if (file) setFile({ ...file, key: crypto.randomUUID() });
  }
  const [selectedId, setSelectedId] = useState<string>();
  const [brief, setBrief] = useState<JobBriefResponse>();
  const [busy, setBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [loading, setLoading] = useState(true);
  const [generatingId, setGeneratingId] = useState<string>();
  const [deletingId, setDeletingId] = useState<string>();
  const [reviewRequest, setReviewRequest] = useState(0);
  const [latestReview, setLatestReview] = useState<{ jobId: string; request: number; review?: InvoiceReview }>();
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const heading = useRef<HTMLHeadingElement>(null);
  const selected = jobs?.find(job => job.id === selectedId);
  const hasActiveJobs = jobs?.some(job => job.status === 'queued' || job.status === 'processing');
  const completedId = !reviewJob && selected?.status === 'completed' ? selected.id : undefined;
  const reviewResult = latestReview?.jobId === completedId && latestReview?.request === reviewRequest ? latestReview : undefined;
  const awaitingReview = !!completedId && !reviewResult;
  const updating = loading || busy || refreshing || !!generatingId || !!deletingId;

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

  useEffect(() => {
    if (!completedId) return;
    const abort = new AbortController();
    getReview(completedId, abort.signal).then(review => {
      if (!abort.signal.aborted) setLatestReview({ jobId: completedId, request: reviewRequest, review });
    }).catch(failure => {
      if (abort.signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else setLatestReview({ jobId: completedId, request: reviewRequest });
    });
    return () => abort.abort();
  }, [completedId, reviewRequest, onSessionExpired]);

  function reportFailure(failure: unknown, fallback: string) {
    if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
    else setError(failure instanceof ApiError ? failure.message : fallback);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || updating || !pipeline) return;
    if (file.value.size > MAX_UPLOAD_BYTES) {
      setError('Choose a file of 10 MiB or less.');
      return;
    }
    const form = event.currentTarget;
    setBusy(true);
    setError('');
    try {
      const job = await uploadInvoice(file.value, file.key, pipeline, compare);
      setJobs(current => [job, ...(current ?? []).filter(item => item.id !== job.id)].slice(0, 50));
      setSelectedId(job.id);
      setBrief(undefined);
      setNotice('');
      setFile(undefined);
      const input = form.querySelector<HTMLInputElement>('#invoice-file');
      if (input) input.value = '';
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
      setReviewRequest(current => current + 1);
    } catch (failure) {
      reportFailure(failure, 'Unable to refresh job statuses.');
    } finally {
      setRefreshing(false);
    }
  }

  async function generateBrief(job: UploadJob) {
    select(job);
    setGeneratingId(job.id);
    setError('');
    try {
      setBrief(await requestJobBrief(job.id));
    } catch (failure) {
      reportFailure(failure, 'Unable to show the upload brief.');
    } finally {
      setGeneratingId(undefined);
    }
  }

  function select(job: UploadJob) {
    setSelectedId(job.id);
    setReviewRequest(current => current + 1);
    setBrief(undefined);
    setNotice('');
  }

  async function remove(job: UploadJob) {
    if (updating || job.status === 'processing') return;
    if (!window.confirm(`Permanently delete “${job.filename}” and its extraction and review history?`)) return;
    setDeletingId(job.id);
    setError('');
    try {
      await deleteUpload(job.id);
      setJobs(current => current?.filter(item => item.id !== job.id));
      if (selectedId === job.id) {
        setSelectedId(undefined);
        setBrief(undefined);
      }
      setNotice(`Deleted ${job.filename}.`);
    } catch (failure) {
      reportFailure(failure, 'Unable to delete the upload. Try again.');
    } finally {
      setDeletingId(undefined);
    }
  }

  if (reviewJob) return <Suspense fallback={<p role="status">Opening invoice review…</p>}>
    <InvoiceReviewWorkspace key={reviewJob.id} job={reviewJob} onSessionExpired={onSessionExpired}
      onClose={() => { setReviewRequest(current => current + 1); onReviewChange(); }} onDirtyChange={onReviewDirty} />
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
      {optionsError && <button className="secondary" type="button" onClick={() => {
        setOptionsError(false);
        setOptionsAttempt(value => value + 1);
      }}>Retry loading extraction methods</button>}
      {capabilities && pipeline && <div className="method-picker">
        <label htmlFor="method">Method for review</label>
        <select id="method" disabled={busy} value={pipeline}
          onChange={event => changeOptions(event.target.value as Pipeline, compare)}>
          {capabilities.pipelines.map(name => <option key={name} value={name}>{pipelineNames[name]}</option>)}
        </select>
        {capabilities.canCompare && <label className="compare-option">
          <input type="checkbox" checked={compare} disabled={busy}
            onChange={event => changeOptions(pipeline, event.target.checked)} />
          {pipeline === 'ensemble-plus' ? 'Compare all four methods' : 'Compare all three methods'}
        </label>}
        {compare && <small>Only {pipelineNames[pipeline]} enters review. The comparison keeps the original results.</small>}
        {pipeline === 'ensemble-plus' ? <small>Retries missing cells in numbered tables on single-page invoices.
          Check recovered text against the original. Headers use rules.</small> :
          (pipeline === 'ensemble' || compare) && <small>The ensemble predicts line items. Rules extract invoice headers.</small>}
      </div>}
      <button className="primary" type="submit" disabled={updating || !pipeline}>Upload and queue</button>
      {busy && <progress aria-label="Uploading invoice" />}
    </form>
    {error && <p className="error" role="alert">{error}</p>}
    <p role="status" className="upload-status">{notice || (selected && `${selected.filename}: ${statusLabels[selected.status]}.`)}</p>
    <section className="upload-card upload-jobs-card" aria-labelledby="upload-jobs">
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
            disabled={!!generatingId || busy || !!deletingId} onClick={() => select(job)}>{job.filename}</button>
          <span className="muted">{job.pipeline && <>{job.compareMethods && 'Compare · '}{pipelineNames[job.pipeline]} · </>}{formatFileSize(job.byteLength)}</span>
          <strong className="job-status">{statusLabels[job.status]}</strong>
          <JobProgress job={job} />
          {job.failureReason && <span className="job-failure">{job.failureReason}</span>}
          <div className="upload-row-actions" role="group" aria-label={`Actions for ${job.filename}`}>
            {job.status === 'completed' && <button type="button" className="primary"
              disabled={updating} onClick={() => { select(job); onReviewChange(job); }}>Review invoice</button>}
            <button type="button" className="secondary" disabled={updating} onClick={() => generateBrief(job)}>
              {generatingId === job.id ? 'Preparing brief…' : 'Generate upload brief'}
            </button>
            {job.status !== 'processing' && <button type="button" className="secondary" disabled={updating}
              onClick={() => remove(job)}>{deletingId === job.id ? 'Deleting…' : 'Delete upload'}</button>}
          </div>
          {selectedId === job.id && brief && <div className="upload-row-brief">
            <UploadBrief job={job} brief={brief} review={reviewResult?.review} awaitingReview={awaitingReview} />
          </div>}
        </li>)}
      </ul>}
    </section>
    {selected?.status === 'completed' && <ExtractionResult key={selected.id} job={selected}
      onSessionExpired={onSessionExpired} review={reviewResult?.review} awaitingReview={awaitingReview} />}
  </main>;
}
