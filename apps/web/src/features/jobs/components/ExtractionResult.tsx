import { useEffect, useState } from 'react';
import { ApiError } from '../../../shared/api/client';
import { fieldLabel } from '../../../shared/utils/field-label';
import { getExtraction, pipelineNames } from '../api/jobs';
import { recoveryNotes } from '../utils/recovery-notes';
import type { InvoiceReview, ReviewField } from '../../review/api/review';
import type { ExtractedField, ExtractedInvoice, Metrics, UploadJob } from '../api/jobs';

function RunMetrics({ metrics }: { metrics: Metrics }) {
  return <span className="muted">{(metrics.elapsedMs / 1000).toFixed(2)} s · {Math.round(metrics.peakRssBytes / 1048576)} MiB RSS</span>;
}

function FieldList({ fields }: { fields: (ExtractedField | ReviewField)[] }) {
  return <dl className="extraction-fields">
    {fields.map(field => {
      const page = ('originalValue' in field ? field.manualSource?.pageIndex ?? field.source?.pageIndex ?? field.sourcePage
        : field.source.pageIndex);
      return <div key={field.id}>
        <dt>{fieldLabel(field.label, field.printedLabel ?? ('custom' in field ? field.custom?.printedLabel : undefined))}</dt>
        <dd>{'printedValue' in field ? field.printedValue ?? field.value : field.value}
          {page !== undefined && <span className="muted"> · Page {page + 1}</span>}
          {'confidence' in field && field.confidence?.score_type === 'probability' && field.confidence.value !== null &&
            <small className="muted"> · Model score {field.confidence.value.toFixed(3)}</small>}
        </dd>
      </div>;
    })}
  </dl>;
}

function Comparison({ result }: { result: ExtractedInvoice }) {
  if (!result.comparison) return null;
  return <section className="method-comparison" aria-label="Original results">
    <h3>Original results before review</h3>
    <p>All methods start with the same OCR. Row counts and model scores cannot establish accuracy.</p>
    {result.tableRecovery && <p>Enhanced time includes the shared ensemble run and additional table checks.</p>}
    <div className="method-grid">
      {result.comparison.map(run => <article key={run.pipeline}>
        <h4>{run.pipeline && pipelineNames[run.pipeline]}</h4>
        <span className="method-badge">{run.pipeline === result.pipeline ? 'Selected for review' : 'Comparison only'}</span>
        <strong>{run.lineItems.length} rows · {run.lineItems.reduce((n, row) => n + row.fields.length, 0)} line-item fields</strong>
        {run.metrics && <RunMetrics metrics={run.metrics} />}
        <details><summary>Headers ({run.headerFields.length})</summary><FieldList fields={run.headerFields} /></details>
        <details open><summary>Line items</summary>
          {run.lineItems.length ? <ol className="extraction-items">
            {run.lineItems.map(row => <li key={row.id}><FieldList fields={row.fields} /></li>)}
          </ol> : <p>No rows detected.</p>}
        </details>
      </article>)}
    </div>
  </section>;
}

export function ExtractionResult({ job, onSessionExpired, review, awaitingReview }: {
  job: UploadJob;
  onSessionExpired: () => void;
  review?: InvoiceReview;
  awaitingReview: boolean;
}) {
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

  return <section className="upload-card" aria-labelledby="extraction-heading">
    <h2 id="extraction-heading">{saved ? 'Reviewed invoice' : 'Extracted invoice'}</h2>
    {error && !awaitingReview && <>
      <p role="alert">Unable to load the extracted invoice.</p>
      <button type="button" className="secondary" onClick={() => {
        setError(false);
        setAttempt(current => current + 1);
      }}>Retry</button>
    </>}
    {(awaitingReview || (!saved && !result && !error)) && <p role="status">Loading invoice fields…</p>}
    {!awaitingReview && headers && items && <>
      {result?.pipeline && <p className="muted">Review method · {pipelineNames[result.pipeline]}
        {result.pipeline === 'ensemble' && ' · rule-based headers and ensemble line items'}</p>}
      {result?.tableRecovery && !saved && <p>{recoveryNotes[result.tableRecovery]}</p>}
      {result?.ocrMetrics && <p>Tesseract OCR · <RunMetrics metrics={result.ocrMetrics} />
        {result.metrics && <> · Selected extraction · <RunMetrics metrics={result.metrics} /></>}</p>}
      {result?.metrics && <small className="muted">RSS is sampled worker memory including resident models.
        Extraction time includes method-specific recovery and excludes shared OCR and model loading.</small>}
      {result?.comparison && <details className="comparison-panel">
        <summary>Compare original results ({result.comparison.length} methods)</summary>
        <Comparison result={result} />
      </details>}
      <h3>Invoice fields</h3>
      {headers.length ? <FieldList fields={headers} /> : <p>No header fields detected.</p>}
      <h3>Line items</h3>
      {items.length ? <ol className="extraction-items">
        {items.map(item => <li key={item.id}><FieldList fields={item.fields} /></li>)}
      </ol> : <p>No line items detected.</p>}
    </>}
  </section>;
}
