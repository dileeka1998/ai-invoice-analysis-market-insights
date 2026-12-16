import { useEffect, useState } from 'react';
import { ApiError } from '../../../shared/api/client';
import { getExtraction, pipelineNames } from '../api/jobs';
import { recoveryNotes } from '../utils/recovery-notes';
import type { InvoiceReview } from '../../review/api/review';
import type { ExtractedInvoice, Metrics, UploadJob } from '../api/jobs';
import { DetailIcon } from './DetailIcon';
import { FieldList, LineTable } from './InvoiceValues';

const seconds = (metrics: Metrics) => (metrics.elapsedMs / 1000).toFixed(2) + ' s';
const memory = (metrics: Metrics) => Math.round(metrics.peakRssBytes / 1048576).toLocaleString() + ' MiB';

function Comparison({ result, sources }: { result: ExtractedInvoice; sources: boolean }) {
  const [headers, setHeaders] = useState(false);
  if (!result.comparison) return null;
  return <section className="comparison-panel" aria-label="Original results">
    <div className="comparison-heading">
      <div>
        <h2>Original results before review</h2>
        <p>All methods start with the same OCR. Row counts and model scores cannot establish accuracy.</p>
      </div>
      <div className="compare-switch" role="group" aria-label="Compare fields">
        <button type="button" aria-pressed={!headers} onClick={() => setHeaders(false)}>Line items</button>
        <button type="button" aria-pressed={headers} onClick={() => setHeaders(true)}>Invoice fields</button>
      </div>
    </div>
    {result.tableRecovery && <p className="method-note">Enhanced time includes the shared ensemble run and additional table checks.</p>}
    <div className="method-grid">
      {result.comparison.map((run, index) => <article className="workspace-panel" key={run.pipeline ?? index}
        data-selected={run.pipeline === result.pipeline}>
        <header>
          <span className="method-flag">{run.pipeline === result.pipeline ? 'Selected for review' : 'Comparison only'}</span>
          <h3>{run.pipeline ? pipelineNames[run.pipeline] : 'Original method'}</h3>
          <dl className="method-stats">
            <div><dt>Rows</dt><dd>{run.lineItems.length}</dd></div>
            <div><dt>Item fields</dt><dd>{run.lineItems.reduce((n, row) => n + row.fields.length, 0)}</dd></div>
            {run.metrics && <div><dt>Time</dt><dd>{seconds(run.metrics)}</dd></div>}
          </dl>
          {run.metrics && <p>Peak RSS · {memory(run.metrics)}</p>}
        </header>
        {headers ? <FieldList fields={run.headerFields} sources={sources} />
          : <LineTable items={run.lineItems} sources={sources} />}
      </article>)}
    </div>
  </section>;
}

function Processing({ result }: { result: ExtractedInvoice }) {
  const stages = [
    { name: 'Tesseract OCR', metrics: result.ocrMetrics },
    { name: result.pipeline ? pipelineNames[result.pipeline] : 'Selected extraction', metrics: result.metrics },
  ];
  const elapsed = stages.reduce((sum, stage) => sum + (stage.metrics?.elapsedMs ?? 0), 0);
  const both = !!(result.metrics && result.ocrMetrics);
  return <section className="workspace-panel processing-panel">
    <h2><DetailIcon name="activity" />Processing time and memory</h2>
    {both && <div className="processing-total">
      <div>OCR and selected extraction <strong>{(elapsed / 1000).toFixed(2)} s</strong></div>
      <div className="stage-bar" aria-hidden="true">
        {stages.map(stage => <span key={stage.name} style={{ flexGrow: stage.metrics?.elapsedMs }} />)}
      </div>
    </div>}
    <div className="stage-list">
      {stages.map(stage => stage.metrics && <div key={stage.name}>
        <h3>{stage.name}</h3>
        <span>{seconds(stage.metrics)}</span><span>{memory(stage.metrics)} peak RSS</span>
      </div>)}
    </div>
    <p>Times include method-specific recovery and exclude model loading, queueing and other comparison runs.
      Peak RSS measures sampled worker memory, including resident models. It excludes child processes such as Tesseract.</p>
  </section>;
}

export function ExtractionResult({ job, onSessionExpired, review, awaitingReview }: {
  job: UploadJob;
  onSessionExpired: () => void;
  review?: InvoiceReview;
  awaitingReview: boolean;
}) {
  const [view, setView] = useState<'invoice' | 'compare' | 'processing'>('invoice');
  const [sources, setSources] = useState(false);
  const [result, setResult] = useState<ExtractedInvoice>();
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const abort = new AbortController();
    getExtraction(job.id, abort.signal).then(setResult).catch(failure => {
      if (abort.signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else setError(true);
    });
    return () => abort.abort();
  }, [job.id, attempt, onSessionExpired]);

  const saved = review && review.revision > 0 ? review : undefined;
  const headers = saved ? saved.headerFields.filter(field => field.value.trim()) : result?.headerFields;
  const items = saved ? saved.lineItems.map(row => ({ ...row, fields: row.fields.filter(field => field.value.trim()) }))
    : result?.lineItems;

  return <section className="extraction-result" aria-label="Extraction results">
    {error && !awaitingReview && <div className="upload-card">
      <p role="alert">Unable to load the original extraction.</p>
      <button type="button" className="secondary" onClick={() => {
        setError(false);
        setAttempt(current => current + 1);
      }}>Retry</button>
    </div>}
    {(awaitingReview || (!saved && !result && !error)) && <p role="status">Loading invoice fields…</p>}
    {!awaitingReview && headers && items && <>
      <div className="detail-tools">
        <div className="detail-switch" role="group" aria-label="Invoice views">
          <button type="button" aria-pressed={view === 'invoice'} onClick={() => setView('invoice')}>
            <DetailIcon name="file" />Invoice</button>
          {result?.comparison && <button type="button" aria-pressed={view === 'compare'} onClick={() => setView('compare')}>
            <DetailIcon name="compare" />Compare methods<span className="field-count">{result.comparison.length}</span>
          </button>}
          {(result?.ocrMetrics || result?.metrics) && <button type="button" aria-pressed={view === 'processing'}
            onClick={() => setView('processing')}><DetailIcon name="activity" />Processing</button>}
        </div>
        {view !== 'processing' && <label className="source-toggle">
          <input type="checkbox" checked={sources} onChange={event => setSources(event.target.checked)} />
          Show sources and scores
        </label>}
      </div>
      {view === 'compare' && result && <Comparison result={result} sources={sources} />}
      {view === 'processing' && result && <Processing result={result} />}
      {view === 'invoice' && <>
        <section className="workspace-panel header-panel">
          <div className="panel-heading">
            <h2 id="extraction-heading"><DetailIcon name="brief" />{saved ? 'Reviewed invoice' : 'Extracted invoice'}</h2>
            {result?.pipeline && <span className="pipeline-label"><DetailIcon name="layers" />{pipelineNames[result.pipeline]}</span>}
          </div>
          {(result?.pipeline === 'ensemble' || result?.pipeline === 'ensemble-plus') &&
            <p className="method-note">Rules extract the invoice headers. The ensemble identifies line items.</p>}
          {result?.tableRecovery && !saved && <p className="recovery-note">{recoveryNotes[result.tableRecovery]}</p>}
          <FieldList fields={headers} sources={sources} />
        </section>
        <section className="workspace-panel">
          <h2><DetailIcon name="list" />Line items <span className="field-count">{items.length}</span></h2>
          <LineTable items={items} sources={sources} />
        </section>
      </>}
    </>}
  </section>;
}
