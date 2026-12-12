import { useId } from 'react';
import type { ChangeEvent } from 'react';
import type { ReviewField } from '../api/review';
import { fieldLabel } from '../../../shared/utils/field-label';

export function ReviewFields({ fields, draft, selected, onEdit, onSelect, pageCount, onSourcePage }: {
  fields: ReviewField[];
  draft: Record<string, string>;
  selected?: string;
  onEdit: (field: ReviewField, value: string) => void;
  onSelect: (field: ReviewField) => void;
  pageCount?: number;
  onSourcePage?: (field: ReviewField, page: number | null) => void;
}) {
  const prefix = useId();
  return <div className="review-field-grid">
    {fields.map((field, index) => {
      const id = `${prefix}-${index}`;
      const label = fieldLabel(field.label, field.custom?.printedLabel ?? field.printedLabel);
      const original = field.edited && field.originalValue !== null ? field.originalValue : undefined;
      const page = field.source?.pageIndex ?? field.sourcePage;
      const state = field.edited ? 'Corrected' : field.originalValue === null && !field.custom ? 'Missing' : undefined;
      const description = [state && `${id}-state`, original !== undefined && `${id}-original`].filter(Boolean).join(' ');
      const input = {
        id, value: draft[field.id] ?? field.value, maxLength: 1000,
        'aria-describedby': description || undefined,
        onChange: (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => onEdit(field, event.currentTarget.value),
      };
      const multiline = field.label === 'line_item_description' || field.label === 'vendor_name'
        || field.value.includes('\n') || field.originalValue?.includes('\n') || input.value.includes('\n');
      return <div key={field.id} className="review-field" data-selected={selected === field.id}
        data-multiline={multiline}>
        <div className="review-field-heading">
          <label htmlFor={id}>{label}</label>
          {page !== undefined && <button type="button" className="review-source-link" aria-pressed={selected === field.id}
            aria-label={`Show source for ${label}, page ${page + 1}`}
            onClick={() => onSelect(field)}>Page {page + 1}</button>}
          {state && <span className="review-field-state" id={`${id}-state`}>{state}</span>}
        </div>
        {multiline ? <textarea {...input} rows={2} /> : <input {...input} />}
        {field.custom && onSourcePage && pageCount && <label className="review-manual-page">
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
