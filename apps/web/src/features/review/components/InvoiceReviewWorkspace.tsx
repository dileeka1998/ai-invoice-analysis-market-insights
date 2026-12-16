import { useEffect, useId, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { PRODUCT_NAME } from '../../../shared/ui/Brand';
import { ApiError } from '../../../shared/api/client';
import type { UploadJob } from '../../jobs/api/jobs';
import { recoveryNotes } from '../../jobs/utils/recovery-notes';
import { changeReviewStatus, getReview, getSource, saveReview } from '../api/review';
import type { CustomFieldDefinition, InvoiceReview, NewReviewRow, ReviewField, ReviewValue, SourceMark, StandardRowValue } from '../api/review';
import { fieldsBySection, pendingField } from '../utils/custom-fields';
import { fieldLabel } from '../../../shared/utils/field-label';
import { AddReviewField } from './AddReviewField';
import { ReviewFields } from './ReviewFields';
import { ReviewSource } from './ReviewSource';
import './review.css';

const rowFieldKeys = {
  line_item_description: 'description',
  line_item_quantity: 'quantity',
  line_item_unit_price_gross: 'unitPrice',
  line_item_amount_gross: 'amount',
} as const;
const newLine = { description: '', quantity: '', unitPrice: '', amount: '' };
type NewRow = { key: string; values: NewReviewRow };
type MarkTarget = { field: ReviewField; trigger: HTMLButtonElement; update: (mark: SourceMark, text?: string) => void };

const statusLabels = { extracted: 'Extracted', corrected: 'Corrected', verified: 'Verified' } as const;

export default function InvoiceReviewWorkspace({ job, onSessionExpired, onClose, onDirtyChange, backLabel = 'Back to uploads' }: {
  job: Pick<UploadJob, 'id' | 'filename'>;
  backLabel?: string;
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
  const [pageDraft, setPageDraft] = useState<Record<string, number | null>>({});
  const [markDraft, setMarkDraft] = useState<Record<string, SourceMark | null>>({});
  const [markTarget, setMarkTarget] = useState<MarkTarget>();
  const [candidate, setCandidate] = useState<{ mark: SourceMark; text?: string }>();
  const [markMode, setMarkMode] = useState<'text' | 'area'>('text');
  const [definitions, setDefinitions] = useState<CustomFieldDefinition[]>([]);
  const [newRows, setNewRows] = useState<NewRow[]>([]);
  const [selected, setSelected] = useState<ReviewField>();
  const [page, setPage] = useState(1);
  const [saving, setSaving] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const heading = useRef<HTMLHeadingElement>(null);
  const formId = useId();
  const dirty = Object.keys(draft).length > 0 || Object.keys(pageDraft).length > 0
    || Object.keys(markDraft).length > 0 || newRows.length > 0 || definitions.length > 0;
  const verified = review?.status === 'verified';
  const originalHeaders = review?.headerFields ?? [];
  const headerFields = originalHeaders.filter(field => !field.custom).sort((first, second) =>
    Number(second.label === 'vendor_name') - Number(first.label === 'vendor_name'));
  const pendingHeaders = definitions.filter(field => field.scope === 'document');
  const pendingColumns = definitions.filter(field => field.scope === 'line_item');
  const columns = [...(review?.customFields ?? []).filter(field => field.scope === 'line_item'), ...pendingColumns];
  const rowFields = review?.lineItems.flatMap(row => row.fields.filter(field => !field.custom)) ?? [];
  const standardColumns = Object.entries(rowFieldKeys).map(([label, key]) => {
    const field = rowFields.find(field => field.label === label);
    return { key, label, caption: fieldLabel(label, field?.printedLabel) };
  });
  const sections = fieldsBySection([
    ...originalHeaders.filter(field => field.custom), ...pendingHeaders.map(field => pendingField(field)),
  ]);
  const canAddField = !saving && (review?.customFields.length ?? 0) + definitions.length < 40;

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
    setSelected(current => current?.id === field.id
      ? { ...field, value, edited: field.originalValue !== null && value !== field.originalValue } : current);
    setDraft(current => {
      const next = { ...current };
      if (value === field.value) delete next[field.id];
      else next[field.id] = value;
      return next;
    });
  }

  function updatePage(field: ReviewField, value: number | null) {
    setPageDraft(current => ({ ...current, [field.id]: value }));
    setSelected(current => current?.id === field.id ? undefined : current);
  }

  function withDraftSources(fields: ReviewField[]) {
    return fields.map(field => ({
      ...field,
      sourcePage: Object.hasOwn(pageDraft, field.id) ? pageDraft[field.id] ?? undefined : field.sourcePage,
      manualSource: Object.hasOwn(markDraft, field.id) ? markDraft[field.id] ?? undefined : field.manualSource,
    }));
  }

  function updateMark(field: ReviewField, mark: SourceMark | null, fill?: string) {
    if (fill) setDraft(current => (current[field.id] ?? field.value).trim()
      ? current : { ...current, [field.id]: fill });
    const original = [...originalHeaders, ...(review?.lineItems.flatMap(row => row.fields) ?? [])]
      .find(value => value.id === field.id)?.manualSource ?? null;
    setMarkDraft(current => {
      const next = { ...current };
      if (JSON.stringify(mark) === JSON.stringify(original)) delete next[field.id];
      else next[field.id] = mark;
      return next;
    });
    setSelected(current => current?.id === field.id ? undefined : current);
  }

  function startMark(field: ReviewField, trigger: HTMLButtonElement, update: (mark: SourceMark, text?: string) => void) {
    const initial = field.manualSource ?? field.source ?? undefined;
    const targetPage = initial?.pageIndex ?? field.sourcePage;
    if (targetPage !== undefined) setPage(targetPage + 1);
    setSelected(field);
    setCandidate(field.manualSource && { mark: field.manualSource });
    setMarkMode('text');
    setMarkTarget({ field: { ...field, value: draft[field.id] ?? field.value }, trigger, update });
    document.getElementById('review-source-heading')?.scrollIntoView({ block: 'nearest' });
  }

  function closeMark() {
    setMarkTarget(undefined);
    setCandidate(undefined);
    markTarget?.trigger.focus({ preventScroll: true });
  }

  function markControls(update: (field: ReviewField, mark: SourceMark | null, fill?: string) => void) {
    if (!file || conflict) return {};
    return {
      onMark: (field: ReviewField, trigger: HTMLButtonElement) =>
        startMark(field, trigger, (mark, fill) => update(field, mark, fill)),
      onClearMark: (field: ReviewField) => {
        if (markTarget?.field.id === field.id) closeMark();
        update(field, null);
      },
    };
  }

  function addDefinition(definition: CustomFieldDefinition) {
    setDefinitions(current => [...current, definition]);
  }

  function removeDefinition(id: string) {
    const prefix = `custom-${id}`;
    setDefinitions(current => current.filter(field => field.id !== id));
    setDraft(current => Object.fromEntries(Object.entries(current).filter(([key]) => !key.startsWith(prefix))));
    setPageDraft(current => Object.fromEntries(Object.entries(current).filter(([key]) => !key.startsWith(prefix))));
    setMarkDraft(current => Object.fromEntries(Object.entries(current).filter(([key]) => !key.startsWith(prefix))));
    if (markTarget?.field.custom?.id === id) closeMark();
    setNewRows(current => current.map(row => ({
      ...row, values: { ...row.values, columns: row.values.columns?.filter(cell => cell.definitionId !== id) },
    })));
    setSelected(current => current?.custom?.id === id ? undefined : current);
  }

  function editNewColumn(rowKey: string, definitionId: string, change: Partial<ReviewValue>, fill?: string) {
    setNewRows(current => current.map(row => {
      if (row.key !== rowKey) return row;
      const columns = row.values.columns ?? [];
      const previous = columns.find(cell => cell.definitionId === definitionId);
      const cell = { definitionId, value: '', ...previous, ...change };
      if (fill && !cell.value.trim()) cell.value = fill;
      const others = columns.filter(item => item.definitionId !== definitionId);
      return {
        ...row,
        values: {
          ...row.values,
          columns: cell.value || cell.sourcePage != null || cell.manualSource ? [...others, cell] : others,
        },
      };
    }));
  }

  function editNewStandardMark(rowKey: string, column: StandardRowValue, mark: SourceMark | null, fill?: string) {
    setNewRows(current => current.map(row => {
      if (row.key !== rowKey) return row;
      const other = (row.values.sourceMarks ?? []).filter(entry => entry.column !== column);
      return { ...row, values: {
        ...row.values,
        [column]: row.values[column].trim() ? row.values[column] : fill ?? row.values[column],
        sourceMarks: mark ? [...other, { column, ...mark }] : other,
      } };
    }));
    setSelected(undefined);
  }

  function focusSource(field: ReviewField) {
    if (markTarget) closeMark();
    const selectedPage = field.manualSource?.pageIndex ?? field.source?.pageIndex ?? field.sourcePage;
    if (selectedPage === undefined) return;
    setSelected(field);
    setPage(selectedPage + 1);
    document.getElementById('review-source-heading')?.scrollIntoView({ block: 'nearest' });
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!review || !dirty || saving || conflict || verified || markTarget) return;
    setSaving(true);
    setError('');
    setNotice('');
    try {
      const fields = new Map([
        ...originalHeaders, ...pendingHeaders.map(field => pendingField(field)),
        ...review.lineItems.flatMap(row => [...row.fields, ...pendingColumns.map(field => pendingField(field, row.id))]),
      ].map(field => [field.id, field.value]));
      const edits = [...new Set([...Object.keys(draft), ...Object.keys(pageDraft), ...Object.keys(markDraft)])].map(fieldId => ({
        fieldId, value: draft[fieldId] ?? fields.get(fieldId) ?? '', sourcePage: pageDraft[fieldId], manualSource: markDraft[fieldId],
      }));
      const updated = await saveReview(job.id, {
        revision: review.revision, edits, newRows: newRows.map(row => row.values), customFields: definitions,
      });
      if (!updated) return;
      setReview(updated);
      setDraft({});
      setPageDraft({});
      setMarkDraft({});
      setSelected(current => current && [...updated.headerFields, ...updated.lineItems.flatMap(row => row.fields)]
        .find(field => field.id === current.id));
      setDefinitions([]);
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

  async function changeStatus() {
    if (!review || dirty || saving || conflict || markTarget) return;
    const action = verified ? 'reopen' : 'verify';
    setSaving(true);
    setError('');
    setNotice('');
    try {
      const updated = await changeReviewStatus(job.id, action, review.revision);
      if (!updated) return;
      setReview(updated);
      setNotice(action === 'verify' ? 'Invoice verified.' : 'Invoice reopened for editing.');
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else {
        setConflict(failure instanceof ApiError && failure.status === 409);
        setError(failure instanceof ApiError ? failure.message : 'Unable to update verification. Try again.');
      }
    } finally {
      setSaving(false);
    }
  }

  function reload() {
    if (dirty && !window.confirm('Discard your unsaved changes and load the latest review?')) return;
    setDraft({});
    setPageDraft({});
    setMarkDraft({});
    closeMark();
    setDefinitions([]);
    setNewRows([]);
    setSelected(undefined);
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
          <span aria-hidden="true">←</span> {backLabel}
        </button>
        <h1 ref={heading} tabIndex={-1}>Review invoice</h1>
        <p className="muted">{job.filename}</p>
        {review && <span className="review-status" data-status={review.status}>{statusLabels[review.status]}</span>}
      </div>
      {review && <div className="review-actions">
        <p role="status" className="review-save-status">{dirty ? 'Unsaved changes' : notice}</p>
        {!verified && <button type="submit" form={formId} className="secondary" disabled={saving || !dirty || conflict || !!markTarget}>
          Save changes
        </button>}
        <button type="button" className="primary" disabled={dirty || saving || conflict || !!markTarget} onClick={() => changeStatus()}>
          {verified ? 'Reopen invoice' : 'Verify invoice'}
        </button>
      </div>}
    </header>
    {error && <p className="error" role="alert">{error}</p>}
    {(conflict || (!review && error)) && <button type="button" className="secondary" onClick={reload}>Reload review</button>}
    {!review && !error && <p role="status">Loading invoice review…</p>}
    {review && <div className="review-layout">
      <ReviewSource job={job} file={file} page={page} pageCount={review.pageCount} selected={selected}
        sourceError={sourceError} onPageChange={value => { setPage(value); if (!markTarget) setSelected(undefined); }}
        marking={markTarget && {
          label: fieldLabel(markTarget.field.label, markTarget.field.custom?.printedLabel ?? markTarget.field.printedLabel),
          field: markTarget.field, mode: markMode,
          candidate: candidate?.mark.pageIndex === page - 1 ? candidate : undefined,
          onModeChange: mode => { setMarkMode(mode); setCandidate(undefined); },
          onChange: (mark, text) => setCandidate({ mark, text }),
          onApply: (manualSource, text) => {
            const fill = text?.trim();
            markTarget.update(manualSource, fill && fill.length <= 1000 ? fill : undefined);
            setSelected({ ...markTarget.field, manualSource });
            closeMark();
          },
          onCancel: closeMark,
        }}
        onRetry={() => { setSourceError(false); setSourceAttempt(current => current + 1); }} />
      <form id={formId} className="review-editor" aria-labelledby="review-fields-heading" onSubmit={submit}>
        <div className="review-pane-heading">
          <h2 id="review-fields-heading">Invoice details</h2>
          <span className="muted">{review.lineItems.length} {review.lineItems.length === 1 ? 'line item' : 'line items'}</span>
        </div>
        {review.verification && <p>Verified on <time dateTime={review.verification.verifiedAt}>
          {new Date(review.verification.verifiedAt).toLocaleString()}
        </time>. Reopen the invoice to edit its values.</p>}
        {review.verification?.currencyUnresolved && <p>Currency unresolved. Exclude these amounts from currency totals.</p>}
        {headerFields.length > 0 && <fieldset className="review-header-fields" disabled={saving}>
          <legend>Invoice fields</legend>
          <ReviewFields fields={withDraftSources(headerFields)} draft={draft} selected={selected?.id} onEdit={edit}
            onSelect={focusSource} onSourcePage={updatePage} pageCount={review.pageCount} readOnly={verified} {...markControls(updateMark)} />
        </fieldset>}
        {!headerFields.length && !sections.size && <p>No invoice fields extracted.</p>}
        {[...sections].map(([section, fields]) => <fieldset className="review-header-fields" key={section} disabled={saving}>
          <legend>{section}</legend>
          <ReviewFields fields={withDraftSources(fields)} draft={draft} selected={selected?.id}
            onEdit={edit} onSelect={focusSource} onSourcePage={updatePage} pageCount={review.pageCount} readOnly={verified} {...markControls(updateMark)} />
        </fieldset>)}
        {!verified && <AddReviewField scope="document" disabled={!canAddField} saving={saving} pending={pendingHeaders}
          onAdd={addDefinition} onRemove={removeDefinition} />}
        <div className="review-line-heading">
          <h3>Line items</h3>
          {!verified && <button type="button" className="secondary" disabled={saving || newRows.length >= 25}
            onClick={() => setNewRows(current => [...current, { key: crypto.randomUUID(), values: { ...newLine } }])}>
            Add line item
          </button>}
        </div>
        {!verified && <AddReviewField scope="line_item" disabled={!canAddField} saving={saving} pending={pendingColumns}
          onAdd={addDefinition} onRemove={removeDefinition} />}
          {review.tableRecovery && !review.revision && <p className="review-recovered-note">{recoveryNotes[review.tableRecovery]}</p>}
          {!review.lineItems.length && !newRows.length && <p>No line items{verified ? '.' : ' yet.'}</p>}
        {review.lineItems.map((row, index) => <fieldset className="review-line-item" key={row.id} disabled={saving}>
          <legend>Line item {index + 1}
            {row.provenance === 'pdf_text' && <span className="review-recovered-note"> · PDF text, check source</span>}
            {row.provenance === 'image_ocr_retry' && <span className="review-recovered-note"> · OCR retry, check source</span>}
              {row.provenance === 'ensemble_table' && <span className="review-recovered-note"> · Recovered table row</span>}
          </legend>
          <ReviewFields fields={withDraftSources([...row.fields, ...pendingColumns.map(field => pendingField(field, row.id))])}
            draft={draft} selected={selected?.id} onEdit={edit} onSelect={focusSource}
            onSourcePage={updatePage} pageCount={review.pageCount} readOnly={verified} {...markControls(updateMark)} />
        </fieldset>)}
        {newRows.map((row, index) => <fieldset className="review-line-item" key={row.key} disabled={saving}>
          <legend>New line item {review.lineItems.length + index + 1}</legend>
          <ReviewFields fields={standardColumns.map(({ key, label, caption }) => ({
            id: `${row.key}-${key}`, label, printedLabel: caption,
            value: row.values[key], originalValue: null, source: null, edited: false,
            sourcePage: row.values.sourcePage ?? undefined,
            manualSource: row.values.sourceMarks?.find(mark => mark.column === key),
          }))}
            draft={{}} selected={selected?.id} onSelect={focusSource} onEdit={(field, value) => {
              setNewRows(current => current.map(entry => entry.key === row.key
                ? { ...entry, values: { ...entry.values, [rowFieldKeys[field.label as keyof typeof rowFieldKeys]]: value } } : entry));
            }} {...markControls((field, mark, fill) =>
              editNewStandardMark(row.key, rowFieldKeys[field.label as keyof typeof rowFieldKeys], mark, fill))} />
          <div className="review-field-grid">
            <label>Source page for standard values
              <select value={row.values.sourcePage ?? ''} onChange={event => {
                const value = event.currentTarget.value;
                setNewRows(current => current.map(entry => entry.key === row.key
                  ? { ...entry, values: { ...entry.values, sourcePage: value === '' ? null : Number(value) } } : entry));
              }}>
                <option value="">Unlinked</option>
                {Array.from({ length: review.pageCount }, (_, index) =>
                  <option key={index} value={index}>{index + 1}</option>)}
              </select>
            </label>
          </div>
          {columns.length > 0 && <ReviewFields fields={columns.map(column => {
            const cell = row.values.columns?.find(value => value.definitionId === column.id);
            return {
              ...pendingField(column), id: `draft-${row.key}-${column.id}`,
              value: cell?.value ?? '', sourcePage: cell?.sourcePage ?? undefined,
              manualSource: cell?.manualSource ?? undefined,
            };
          })} draft={{}} selected={selected?.id} pageCount={review.pageCount}
            onEdit={(field, value) => editNewColumn(row.key, field.custom!.id, { value })}
            onSourcePage={(field, sourcePage) => {
              editNewColumn(row.key, field.custom!.id, { sourcePage });
              setSelected(current => current?.id === field.id ? undefined : current);
            }}
            onSelect={focusSource} {...markControls((field, manualSource, fill) => {
              editNewColumn(row.key, field.custom!.id, { manualSource }, fill);
              setSelected(undefined);
            })} />}
          <button type="button" className="secondary"
            onClick={() => {
              if (markTarget?.field.id.includes(row.key)) closeMark();
              if (selected?.id.includes(row.key)) setSelected(undefined);
              setNewRows(current => current.filter(entry => entry.key !== row.key));
            }}>Remove new line item</button>
        </fieldset>)}
        {review.history.length > 0 && <details className="review-history">
          <summary>Recent changes</summary>
          <ol>{review.history.map(event => <li key={event.revision}>
            <strong>Revision {event.revision}</strong>{' '}
            <time dateTime={event.createdAt}>{new Date(event.createdAt).toLocaleString()}</time>
            <ul>{event.changes.map(change => 'fieldId' in change ? <li key={change.fieldId}>
              {change.rowId !== null && `Line item ${review.lineItems.findIndex(row => row.id === change.rowId) + 1}, `}
              {change.event ? `Added ${change.event === 'column_added' ? 'column' : 'field'}: ${change.label}` : <>
                {fieldLabel(change.label, change.printedLabel ?? (change.fieldId.startsWith('custom-') ? change.label : undefined))}
                {/[=:]$/.test(change.printedLabel ?? change.label) ? '' : ':'}
                {change.before !== change.after && ` ${change.before ?? '(empty)'} → ${change.after || '(empty)'}`}
                {change.afterManualSource !== undefined && (change.afterManualSource
                  ? ` Source mark ${change.beforeManualSource ? 'updated' : 'added'} on page ${change.afterManualSource.pageIndex + 1}`
                  : ' Source mark cleared')}
                {change.afterPage !== undefined && ` Source page ${change.beforePage == null ? 'unlinked' : change.beforePage + 1} → ${change.afterPage === null ? 'unlinked' : change.afterPage + 1}`}
              </>}
            </li> : <li key={change.event}>{change.event === 'reopened' ? 'Invoice reopened for editing'
              : change.currencyUnresolved ? 'Invoice verified with currency unresolved' : 'Invoice verified'}</li>)}</ul>
          </li>)}</ol>
        </details>}
      </form>
    </div>}
  </main>;
}
