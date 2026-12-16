import { useEffect, useRef, useState } from 'react';
import { ApiError } from '../../../shared/api/client';
import { deleteUpload, getJobs, pipelineNames } from '../api/jobs';
import type { JobPage, JobQuery, UploadDetail, UploadJob } from '../api/jobs';
import { formatFileSize, reviewLabels, statusLabels } from '../utils/job-status';
import { DetailIcon } from './DetailIcon';
import { ReviewChip } from './ReviewChip';
import { JobProgress } from './JobProgress';

export const initialQuery: JobQuery = { search: '', status: '', reviewStatus: '', pipeline: '', page: 1, pageSize: 5 };
const timestamp = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });

export function UploadJobs({ query, onQuery, onOpen, onSessionExpired, paused, onNotice }: {
  query: JobQuery;
  onQuery: (query: JobQuery) => void;
  onOpen: (detail: UploadDetail, trigger: HTMLButtonElement) => void;
  onSessionExpired: () => void;
  paused: boolean;
  onNotice: (notice: string) => void;
}) {
  const [result, setResult] = useState<{ query: JobQuery; data: JobPage }>();
  const heading = useRef<HTMLHeadingElement>(null);
  const page = result?.query === query ? result.data : undefined;
  const [loading, setLoading] = useState(true);
  const [refresh, setRefresh] = useState(0);
  const [error, setError] = useState('');
  const [deletingId, setDeletingId] = useState<string>();
  const filtered = Boolean(query.search || query.status || query.reviewStatus || query.pipeline);
  const total = page?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / query.pageSize));
  const offset = (query.page - 1) * query.pageSize;

  useEffect(() => {
    if (paused || deletingId) return;
    const abort = new AbortController();
    let timer: number;
    setLoading(true);
    setError('');
    async function load(polling = false) {
      try {
        const result = await getJobs(query, abort.signal);
        if (abort.signal.aborted) return;
        const lastPage = Math.max(1, Math.ceil(result.total / query.pageSize));
        if (query.page > lastPage) {
          onQuery({ ...query, page: lastPage });
          return;
        }
        setResult({ query, data: result });
        setError('');
        if (result.hasActive) timer = window.setTimeout(() => load(true), 3000);
      } catch (failure) {
        if (abort.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) return onSessionExpired();
        if (polling) {
          setError('Unable to refresh job statuses. Retrying…');
          timer = window.setTimeout(() => load(true), 3000);
        } else setError('Unable to load upload jobs. Try refreshing.');
      } finally {
        if (!abort.signal.aborted) setLoading(false);
      }
    }
    timer = window.setTimeout(load, query.search ? 220 : 0);
    return () => { abort.abort(); window.clearTimeout(timer); };
  }, [query, onQuery, refresh, onSessionExpired, paused, deletingId]);

  async function remove(job: UploadJob) {
    if (deletingId || job.status === 'processing') return;
    if (!window.confirm(`Permanently delete “${job.filename}” and its extraction and review history?`)) return;
    setDeletingId(job.id);
    try {
      await deleteUpload(job.id);
      onNotice(`Deleted ${job.filename}.`);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else onNotice(failure instanceof ApiError ? failure.message : 'Unable to delete the upload. Try again.');
    } finally {
      setDeletingId(undefined);
    }
  }

  function change(changes: Partial<JobQuery>) {
    if (changes.page || changes.pageSize) {
      heading.current?.focus({ preventScroll: true });
      heading.current?.scrollIntoView({ block: 'nearest' });
    }
    onNotice('');
    onQuery({ ...query, page: 1, ...changes });
  }

  return <section className="workspace-panel upload-jobs-card" aria-labelledby="upload-jobs">
    <div className="upload-section-header">
      <h2 id="upload-jobs" tabIndex={-1} ref={heading}>
        <DetailIcon name="list" />Upload jobs {page && <span className="field-count">{total}</span>}
      </h2>
      <button type="button" className="secondary" onClick={() => setRefresh(value => value + 1)}
        disabled={loading || paused || !!deletingId}><DetailIcon name="refresh" />Refresh jobs</button>
    </div>
    <div className="job-filters" role="group" aria-label="Filter uploads">
      <label>File name
        <span className="job-search"><DetailIcon name="search" />
          <input type="search" placeholder="Search uploads" maxLength={200} value={query.search}
            onChange={event => change({ search: event.target.value })} />
        </span>
      </label>
      <label>Processing status
        <select value={query.status} onChange={event => change({ status: event.target.value as JobQuery['status'] })}>
          <option value="">All statuses</option>
          {Object.entries(statusLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      <label>Review status
        <select value={query.reviewStatus} onChange={event => change({ reviewStatus: event.target.value as JobQuery['reviewStatus'] })}>
          <option value="">All reviews</option>
          {Object.entries(reviewLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      <label>Extraction method
        <select value={query.pipeline} onChange={event => change({ pipeline: event.target.value as JobQuery['pipeline'] })}>
          <option value="">All methods</option>
          {Object.entries(pipelineNames).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      <button type="button" className="clear-filters" disabled={!filtered}
        onClick={() => change({ ...initialQuery, pageSize: query.pageSize })}>Clear filters</button>
    </div>
    {error && <p className="error" role="alert">{error}</p>}
    {!page && !error && <p role="status">Loading upload jobs…</p>}
    {page && <div aria-busy={loading} className="jobs-page">
      {!total ? <p className="jobs-empty">{filtered ? 'No uploads match these filters.' : 'No uploads yet.'}</p> :
        <>
          <div className="job-columns" aria-hidden="true">
            <span>Invoice file</span><span>Method</span><span>Processing</span><span>Review status</span><span>Actions</span>
          </div>
          <ul className="upload-list">
            {page.items.map(job => <li key={job.id}>
              <div className="job-file">
                <span className="file-type" aria-hidden="true" data-pdf={job.mediaType === 'application/pdf'}>
                  {job.mediaType === 'application/pdf' ? 'PDF' : job.mediaType === 'image/png' ? 'PNG' : 'JPG'}
                </span>
                {job.status === 'completed' ? <button className="job-link" type="button" disabled={paused || !!deletingId}
                  onClick={event => onOpen({ job, kind: 'details' }, event.currentTarget)}>
                  {job.filename}
                </button> : <strong>{job.filename}</strong>}
                <span className="muted"><time dateTime={job.createdAt}>{timestamp.format(new Date(job.createdAt))}</time>
                  {' · '}{formatFileSize(job.byteLength)}</span>
              </div>
              <span className="job-method">
                {job.pipeline ? pipelineNames[job.pipeline] : 'Default method'}
                {job.compareMethods && <small><DetailIcon name="compare" />Comparison</small>}
              </span>
              <strong className="job-status" data-status={job.status}>
                <DetailIcon name={job.status === 'completed' ? 'check' : job.status === 'processing' || job.status === 'queued' ? 'clock' : 'alert'} />
                {statusLabels[job.status]}
              </strong>
              {job.reviewStatus ? <ReviewChip status={job.reviewStatus} /> : <span className="review-pending">No review</span>}
              <div className="upload-row-actions" role="group" aria-label={`Actions for ${job.filename}`}>
                {job.status === 'completed' && <button type="button" className="primary" disabled={paused || !!deletingId}
                  onClick={event => onOpen({ job, kind: 'review' }, event.currentTarget)} aria-label="Review invoice" title="Review invoice">
                  <DetailIcon name="edit" />Review</button>}
                <button type="button" className="secondary" disabled={paused || !!deletingId}
                  onClick={event => onOpen({ job, kind: 'brief' }, event.currentTarget)} aria-label="Generate upload brief" title="Generate upload brief">
                  <DetailIcon name="brief" />Brief</button>
                {job.status !== 'processing' && <button type="button" className="secondary delete-upload"
                  disabled={loading || paused || !!deletingId} onClick={() => remove(job)} aria-label="Delete upload" title="Delete upload">
                  {deletingId === job.id ? '…' : <DetailIcon name="trash" />}</button>}
              </div>
              <JobProgress job={job} />
              {job.failureReason && <span className="job-failure">{job.failureReason}</span>}
            </li>)}
          </ul>
        </>}
      <nav className="job-pager" aria-label="Upload pages">
        <span role="status">{total ? `${offset + 1}–${offset + page.items.length} of ${total}` : '0 uploads'}</span>
        <label>Per page
          <select value={query.pageSize} onChange={event => change({ pageSize: Number(event.target.value) })}>
            {[5, 10, 25, 50].map(n => <option key={n}>{n}</option>)}
          </select>
        </label>
        <div>
          <button type="button" className="secondary" disabled={loading || query.page <= 1}
            onClick={() => change({ page: query.page - 1 })}>Previous</button>
          <span>Page {query.page} of {pages}</span>
          <button type="button" className="secondary" disabled={loading || query.page >= pages}
            onClick={() => change({ page: query.page + 1 })}>Next</button>
        </div>
      </nav>
    </div>}
  </section>;
}
