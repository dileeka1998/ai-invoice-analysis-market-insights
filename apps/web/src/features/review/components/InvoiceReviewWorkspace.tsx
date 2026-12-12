import { useEffect, useId, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { PRODUCT_NAME } from '../../../shared/ui/Brand';
import { ApiError } from '../../../shared/api/client';
import type { UploadJob } from '../../jobs/api/jobs';
import { getReview, getSource, saveReview } from '../api/review';
import type { InvoiceReview, NewReviewRow, ReviewField } from '../api/review';
import { fieldLabel } from '../utils/field-label';
import { ReviewFields } from './ReviewFields';
import { ReviewSource } from './ReviewSource';
import './review.css';

const manualFields = { description: 'Description', quantity: 'Quantity', unitPrice: 'Gross unit price', amount: 'Gross amount' };
const rowKeys = Object.keys(manualFields) as (keyof NewReviewRow)[];
const newLine = { description: '', quantity: '', unitPrice: '', amount: '' };

export default function InvoiceReviewWorkspace({ job, onSessionExpired, onClose, onDirtyChange }: {
  job: UploadJob;
  onSessionExpired: () => void;
  onClose: () => void;
  onDirtyChange: (dirty: boolean) => void;
}) {
  const [review, setReview] = useState<InvoiceReview>();
  const [file, setFile] = useState<Blob>();
  const [sourceError, setSourceError] = useState(false);
  const [sourceAttempt, setSourceAttempt] = useState(0);
  const [attempt, setAttempt] = useState(0);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [newRows, setNewRows] = useState<{ key: string; values: NewReviewRow }[]>([]);
  const [selected, setSelected] = useState<ReviewField>();
  const [page, setPage] = useState(1);
  const [saving, setSaving] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const heading = useRef<HTMLHeadingElement>(null);
  const formId = useId();
  const dirty = Object.keys(draft).length > 0 || newRows.length > 0;
  const headerFields = [...(review?.headerFields ?? [])].sort((first, second) =>
    Number(second.label === 'vendor_name') - Number(first.label === 'vendor_name'));

  useEffect(() => {
    document.title = `Review invoice | ${PRODUCT_NAME}`;
    heading.current?.focus();
  }, []);
  useEffect(() => {
    const abort = new AbortController();
    getReview(job.id, abort.signal).then(setReview).catch(failure => {
      if (abort.signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else setError('Unable to load the invoice review.');
    });
    return () => abort.abort();
  }, [job.id, attempt, onSessionExpired]);

  useEffect(() => {
    const abort = new AbortController();
    getSource(job.id, abort.signal).then(setFile).catch(failure => {
      if (abort.signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else setSourceError(true);
    });
    return () => abort.abort();
  }, [job.id, sourceAttempt, onSessionExpired]);

  useEffect(() => {
    onDirtyChange(dirty);
    if (!dirty) return;
    function beforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault();
      event.returnValue = '';
    }
    window.addEventListener('beforeunload', beforeUnload);
    return () => {
      onDirtyChange(false);
      window.removeEventListener('beforeunload', beforeUnload);
    };
  }, [dirty, onDirtyChange]);

  function edit(field: ReviewField, value: string) {
    setDraft(current => {
      const next = { ...current };
      if (value === field.value) delete next[field.id];
      else next[field.id] = value;
      return next;
    });
  }

  function focusSource(field: ReviewField) {
    if (!field.source) return;
    setSelected(field);
    setPage(field.source.pageIndex + 1);
    document.getElementById('review-source-heading')?.scrollIntoView({ block: 'nearest' });
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!review || !dirty || saving || conflict) return;
    setSaving(true);
    setError('');
    setNotice('');
    try {
      const edits = Object.entries(draft).map(([fieldId, value]) => ({ fieldId, value }));
      const updated = await saveReview(job.id, review.revision, edits, newRows.map(row => row.values));
      setReview(updated);
      setDraft({});
      setNewRows([]);
      setNotice(updated.revision === review.revision ? 'No changes to save.' : `Saved revision ${updated.revision}.`);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else {
        setConflict(failure instanceof ApiError && failure.status === 409);
        setError(failure instanceof ApiError ? failure.message : 'Unable to save the changes. Try again.');
      }
    } finally {
      setSaving(false);
    }
  }

  function reload() {
    if (dirty && !window.confirm('Discard your unsaved changes and load the latest review?')) return;
    setDraft({});
    setNewRows([]);
    setError('');
    setReview(undefined);
    setConflict(false);
    setAttempt(current => current + 1);
  }

  return <main className="content invoice-review">
    <header className="review-header">
      <div className="review-title">
        <button type="button" className="review-back" disabled={saving}
          onClick={() => { if (!dirty || window.confirm('Leave this review and discard unsaved changes?')) onClose(); }}>
          <span aria-hidden="true">←</span> Back to uploads
        </button>
        <h1 ref={heading} tabIndex={-1}>Review invoice</h1>
        <p className="muted">{job.filename}</p>
      </div>
      {review && <div className="review-actions">
        <p role="status" className="review-save-status">{dirty ? 'Unsaved changes' : notice}</p>
        <button type="submit" form={formId} className="primary" disabled={saving || !dirty || conflict}>
          {saving ? 'Saving…' : 'Save changes'}
        </button>
      </div>}
    </header>
    {error && <p className="error" role="alert">{error}</p>}
    {(conflict || (!review && error)) && <button type="button" className="secondary" onClick={reload}>Reload review</button>}
    {!review && !error && <p role="status">Loading invoice review…</p>}
    {review && <div className="review-layout">
      <ReviewSource job={job} file={file} page={page} pageCount={review.pageCount} selected={selected}
        sourceError={sourceError} onPageChange={value => { setPage(value); setSelected(undefined); }}
        onRetry={() => { setSourceError(false); setSourceAttempt(current => current + 1); }} />
      <form id={formId} className="review-editor" aria-labelledby="review-fields-heading" onSubmit={submit}>
        <div className="review-pane-heading">
          <h2 id="review-fields-heading">Invoice details</h2>
          <span className="muted">{review.lineItems.length} {review.lineItems.length === 1 ? 'line item' : 'line items'}</span>
        </div>
        <fieldset className="review-header-fields" disabled={saving}>
          <legend>Invoice fields</legend>
          <ReviewFields fields={headerFields} draft={draft} selected={selected?.id} onEdit={edit} onSelect={focusSource} />
        </fieldset>
        <div className="review-line-heading">
          <h3>Line items</h3>
          <button type="button" className="secondary" disabled={saving || newRows.length >= 25}
            onClick={() => setNewRows(current => [...current, { key: crypto.randomUUID(), values: { ...newLine } }])}>
            Add line item
          </button>
        </div>
        {!review.lineItems.length && !newRows.length && <p>No line items yet.</p>}
        {review.lineItems.map((row, index) => <fieldset className="review-line-item" key={row.id} disabled={saving}>
          <legend>Line item {index + 1}</legend>
          <ReviewFields fields={row.fields} draft={draft} selected={selected?.id} onEdit={edit} onSelect={focusSource} />
        </fieldset>)}
        {newRows.map((row, index) => <fieldset className="review-line-item" key={row.key} disabled={saving}>
          <legend>New line item {review.lineItems.length + index + 1}</legend>
          <div className="review-field-grid">
            {rowKeys.map(key => <label key={key}>{manualFields[key]}
              <input value={row.values[key]} maxLength={1000} onChange={event => {
                const value = event.currentTarget.value;
                setNewRows(current => current.map(entry => entry.key === row.key
                  ? { ...entry, values: { ...entry.values, [key]: value } } : entry));
              }} />
            </label>)}
          </div>
          <button type="button" className="secondary"
            onClick={() => setNewRows(current => current.filter(entry => entry.key !== row.key))}>Remove new line item</button>
        </fieldset>)}
        {review.history.length > 0 && <details className="review-history">
          <summary>Recent changes</summary>
          <ol>{review.history.map(event => <li key={event.revision}>
            <strong>Revision {event.revision}</strong>{' '}
            <time dateTime={event.createdAt}>{new Date(event.createdAt).toLocaleString()}</time>
            <ul>{event.changes.map(change => <li key={change.fieldId}>
              {change.rowId !== null && `Line item ${review.lineItems.findIndex(row => row.id === change.rowId) + 1}, `}
              {fieldLabel(change.label)}: {change.before ?? '(empty)'} → {change.after || '(empty)'}
            </li>)}</ul>
          </li>)}</ol>
        </details>}
      </form>
    </div>}
  </main>;
}
