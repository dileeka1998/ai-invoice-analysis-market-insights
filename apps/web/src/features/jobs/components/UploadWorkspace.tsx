import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { ApiError } from '../../../shared/api/client';
import { PRODUCT_NAME } from '../../../shared/ui/Brand';
import { getPipelines, pipelineNames, uploadInvoice } from '../api/jobs';
import type { Capabilities, Pipeline, UploadDetail } from '../api/jobs';
import { UploadDetailWorkspace } from './UploadDetailWorkspace';
import { initialQuery, UploadJobs } from './UploadJobs';
import { BannerWaves } from '../../../shared/ui/BannerWaves';
import { DetailIcon } from './DetailIcon';
import { formatFileSize } from '../utils/job-status';
import './uploads.css';

const InvoiceReviewWorkspace = lazy(() => import('../../review/components/InvoiceReviewWorkspace'));
const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

export function UploadWorkspace({ onSessionExpired, onReviewDirty, detail, onDetailChange }: {
  onSessionExpired: () => void;
  onReviewDirty: (dirty: boolean) => void;
  detail?: UploadDetail;
  onDetailChange: (detail?: UploadDetail) => void;
}) {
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

  const [query, setQuery] = useState(initialQuery);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const heading = useRef<HTMLHeadingElement>(null);
  const previous = useRef<{ trigger: HTMLButtonElement; scroll: number } | null>(null);

  useEffect(() => {
    if (detail) {
      window.scrollTo(0, 0);
      return;
    }
    document.title = `Uploads | ${PRODUCT_NAME}`;
    if (previous.current) {
      const { trigger, scroll } = previous.current;
      window.scrollTo(0, scroll);
      (trigger.isConnected ? trigger : heading.current)?.focus({ preventScroll: true });
      previous.current = null;
    } else heading.current?.focus();
  }, [detail]);

  function open(next: UploadDetail, trigger: HTMLButtonElement) {
    previous.current = { trigger, scroll: window.scrollY };
    onDetailChange(next);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || busy || !pipeline) return;
    if (file.value.size > MAX_UPLOAD_BYTES) {
      setError('Choose a file of 10 MiB or less.');
      return;
    }
    const form = event.currentTarget;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const job = await uploadInvoice(file.value, file.key, pipeline, compare);
      setQuery(current => ({ ...initialQuery, pageSize: current.pageSize }));
      setNotice(`Uploaded ${job.filename}.`);
      setFile(undefined);
      const input = form.querySelector<HTMLInputElement>('#invoice-file');
      if (input) input.value = '';
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else setError(failure instanceof ApiError ? failure.message : 'Unable to upload. Submit again to retry the same request.');
    } finally {
      setBusy(false);
    }
  }

  return <>
    {detail && (detail.kind === 'review' ? <Suspense fallback={<p role="status">Opening invoice review…</p>}>
      <InvoiceReviewWorkspace key={detail.job.id} job={detail.job} onSessionExpired={onSessionExpired}
        onClose={() => onDetailChange()} onDirtyChange={onReviewDirty} />
    </Suspense> : <UploadDetailWorkspace key={detail.job.id} detail={detail} onSessionExpired={onSessionExpired}
      onClose={() => onDetailChange()} onReview={job => onDetailChange({ kind: 'review', job })} />)}
    <main hidden={!!detail} className="workspace-page upload-workspace">
      <h1 ref={heading} tabIndex={-1}>Uploads</h1>
      <form className="workspace-banner upload-form" aria-label="Upload an invoice" onSubmit={submit} aria-busy={busy}>
        <BannerWaves />
        <div className="file-picker">
          <DetailIcon name={file ? 'file' : 'upload'} />
          <div>
            <label htmlFor="invoice-file">{file ? file.value.name : 'Choose an invoice or drop it here'}</label>
            <p id="invoice-file-hint">{file ? formatFileSize(file.value.size) + ' · Choose another file' : 'PDF, PNG or JPEG, up to 10 MiB'}</p>
          </div>
          <input id="invoice-file" aria-label="Invoice file" type="file" accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
            aria-describedby="invoice-file-hint" required disabled={busy}
            onChange={event => {
              if ((event.currentTarget.files?.length ?? 0) > 1) {
                event.currentTarget.value = '';
                setFile(undefined);
                setError('Choose one invoice at a time.');
                return;
              }
              const value = event.currentTarget.files?.[0];
              setFile(value ? { value, key: crypto.randomUUID() } : undefined);
              setError('');
            }} />
        </div>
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
        <button className="primary" type="submit" disabled={busy || !pipeline}>
          <DetailIcon name="arrow" />{busy ? 'Uploading…' : 'Upload and queue'}
        </button>
        {busy && <progress aria-label="Uploading invoice" />}
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      <p role="status" className="upload-status">{notice}</p>
      <UploadJobs query={query} onQuery={setQuery} onOpen={open} onSessionExpired={onSessionExpired}
        paused={!!detail || busy} onNotice={setNotice} />
    </main>
  </>;
}
