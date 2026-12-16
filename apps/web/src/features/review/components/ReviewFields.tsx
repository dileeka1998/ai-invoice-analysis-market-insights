import { useId } from 'react';
import type { ChangeEvent } from 'react';
import type { ReviewField } from '../api/review';
import { fieldLabel } from '../../../shared/utils/field-label';

export function ReviewFields({ fields, draft, selected, onEdit, onSelect, pageCount, onSourcePage, onMark, onClearMark, readOnly }: {
  fields: ReviewField[];
  draft: Record<string, string>;
  selected?: string;
  onEdit: (field: ReviewField, value: string) => void;
  onSelect: (field: ReviewField) => void;
  pageCount?: number;
  onSourcePage?: (field: ReviewField, page: number | null) => void;
  onMark?: (field: ReviewField, trigger: HTMLButtonElement) => void;
  onClearMark?: (field: ReviewField) => void;
  readOnly?: boolean;
}) {
  const prefix = useId();
  return <div className="review-field-grid">
    {fields.map((field, index) => {
      const id = `${prefix}-${index}`;
      const label = fieldLabel(field.label, field.custom?.printedLabel ?? field.printedLabel);
      const original = field.edited && field.originalValue !== null ? field.originalValue : undefined;
      const page = field.manualSource?.pageIndex ?? field.source?.pageIndex ?? field.sourcePage;
      const value = draft[field.id] ?? field.value;
      const terms = /^(?:printed_)?terms(?:\s+(?:and|&)\s+|_and_)conditions\s*[:=]?$/i.test(field.label.trim());
      const missing = !terms && !value.trim() && (!field.custom || (field.custom.scope === 'document'
        && /^(?:(?:invoice\s+)?currency|grand total|invoice total)\s*[:=]?$/i.test(field.custom.printedLabel.trim())));
      const originalLocation = !field.manualSource && !!field.source && field.originalValue !== null && value !== field.originalValue;
      const state = missing ? 'Missing' : field.edited ? 'Corrected' : undefined;
      const description = [state && `${id}-state`, original !== undefined && `${id}-original`].filter(Boolean).join(' ');
      const input = {
        id, value, maxLength: 1000, readOnly,
        'aria-describedby': description || undefined,
        onChange: (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => onEdit(field, event.currentTarget.value),
      };
      const multiline = terms || field.label === 'line_item_description' || field.label === 'vendor_name'
        || field.value.includes('\n') || field.originalValue?.includes('\n') || input.value.includes('\n');
      return <div key={field.id} className="review-field" data-selected={selected === field.id} data-missing={missing}
        data-multiline={multiline}>
        <div className="review-field-heading">
          <label htmlFor={id}>{label}</label>
          {page !== undefined && <button type="button" className="review-source-link" aria-pressed={selected === field.id}
            aria-label={`Show ${originalLocation ? 'original OCR source' : 'source'} for ${label}, page ${page + 1}`}
            onClick={() => onSelect({ ...field, value })}>{originalLocation ? 'OCR page' : 'Page'} {page + 1}</button>}
          {field.manualSource && <span className="review-field-state">Reviewer-marked</span>}
          {state && <span className="review-field-state" id={`${id}-state`}>{state}</span>}
        </div>
        {multiline ? <textarea {...input} rows={terms ? 3 : 2} /> : <input {...input} />}
        {!readOnly && onMark && <div className="review-mark-actions">
          <button type="button" className="review-source-link"
            aria-label={`${field.manualSource ? 'Adjust' : 'Mark'} source for ${label}`}
            onClick={event => onMark(field, event.currentTarget)}>
            {field.manualSource ? 'Adjust mark' : 'Mark source'}
          </button>
          {field.manualSource && onClearMark && <button type="button" className="review-source-link"
            aria-label={`Clear source mark for ${label}`} onClick={event => {
              const markButton = event.currentTarget.previousElementSibling;
              if (markButton instanceof HTMLButtonElement) markButton.focus();
              onClearMark(field);
            }}>Clear mark</button>}
        </div>}
        {!readOnly && !field.source && !field.manualSource && onSourcePage && pageCount && <label className="review-manual-page">
          <span>Source page</span>
          <select aria-label={`Source page for ${label}`} value={field.sourcePage ?? ''}
            onChange={event => {
              const value = event.currentTarget.value;
              onSourcePage(field, value === '' ? null : Number(value));
            }}>
            <option value="">Unlinked</option>
            {Array.from({ length: pageCount }, (_, pageIndex) => <option key={pageIndex} value={pageIndex}>{pageIndex + 1}</option>)}
          </select>
        </label>}
        {original !== undefined && <small id={`${id}-original`}>Original: {original}</small>}
      </div>;
    })}
  </div>;
}
