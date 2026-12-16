import { useEffect, useState } from 'react';
import { ApiError } from '../../../shared/api/client';
import { fieldLabel } from '../../../shared/utils/field-label';
import { getExtraction } from '../api/jobs';
import type { InvoiceReview, ReviewField } from '../../review/api/review';
import type { ExtractedField, ExtractedInvoice, UploadJob } from '../api/jobs';

function FieldList({ fields }: { fields: (ExtractedField | ReviewField)[] }) {
  return <dl className="extraction-fields">
    {fields.map(field => {
      const page = ('originalValue' in field ? field.manualSource?.pageIndex ?? field.source?.pageIndex ?? field.sourcePage
        : field.source.pageIndex);
      return <div key={field.id}>
        <dt>{fieldLabel(field.label, field.printedLabel ?? ('custom' in field ? field.custom?.printedLabel : undefined))}</dt>
        <dd>{'printedValue' in field ? field.printedValue ?? field.value : field.value}
          {page !== undefined && <span className="muted"> · Page {page + 1}</span>}
        </dd>
      </div>;
    })}
  </dl>;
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
    <p>{job.filename}</p>
    {error && !saved && !awaitingReview && <>
      <p role="alert">Unable to load the extracted invoice.</p>
      <button type="button" className="secondary" onClick={() => {
        setError(false);
        setAttempt(current => current + 1);
      }}>Retry</button>
    </>}
    {(awaitingReview || (!saved && !result && !error)) && <p role="status">Loading invoice fields…</p>}
    {!awaitingReview && headers && items && <>
      {result?.pipeline && <p className="muted">{result.pipeline === 'layoutlmv3'
        ? 'Tesseract OCR + LayoutLMv3 (experimental)' : 'Tesseract OCR + rules'}</p>}
      <h3>Invoice fields</h3>
      {headers.length ? <FieldList fields={headers} /> : <p>No header fields detected.</p>}
      <h3>Line items</h3>
      {items.length ? <ol className="extraction-items">
        {items.map(item => <li key={item.id}><FieldList fields={item.fields} /></li>)}
      </ol> : <p>No line items detected.</p>}
    </>}
  </section>;
}
