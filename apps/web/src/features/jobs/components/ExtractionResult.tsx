import { useEffect, useState } from 'react';
import { ApiError } from '../../../shared/api/client';
import { fieldLabel } from '../../../shared/utils/field-label';
import { getExtraction } from '../api/jobs';
import type { ExtractedField, ExtractedInvoice, UploadJob } from '../api/jobs';

function FieldList({ fields }: { fields: ExtractedField[] }) {
  return <dl className="extraction-fields">
    {fields.map(field => <div key={field.id}>
      <dt>{fieldLabel(field.label, field.printedLabel)}</dt>
      <dd>{field.printedValue ?? field.value} <span className="muted">· Page {field.source.pageIndex + 1}</span></dd>
    </div>)}
  </dl>;
}

export function ExtractionResult({ job, onSessionExpired }: {
  job: UploadJob;
  onSessionExpired: () => void;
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

  return <section className="upload-card" aria-labelledby="extraction-heading">
    <h2 id="extraction-heading">Extracted invoice</h2>
    <p>{job.filename}</p>
    {error && <>
      <p role="alert">Unable to load the extracted invoice.</p>
      <button type="button" className="secondary" onClick={() => {
        setError(false);
        setAttempt(current => current + 1);
      }}>Retry</button>
    </>}
    {!result && !error && <p role="status">Loading invoice fields…</p>}
    {result && <>
      {result.pipeline && <p className="muted">{result.pipeline === 'layoutlmv3'
        ? 'Tesseract OCR + LayoutLMv3 (experimental)' : 'Tesseract OCR + rules'}</p>}
      <h3>Invoice fields</h3>
      {result.headerFields.length ? <FieldList fields={result.headerFields} /> : <p>No header fields detected.</p>}
      <h3>Line items</h3>
      {result.lineItems.length ? <ol className="extraction-items">
        {result.lineItems.map(item => <li key={item.id}><FieldList fields={item.fields} /></li>)}
      </ol> : <p>No line items detected.</p>}
    </>}
  </section>;
}
