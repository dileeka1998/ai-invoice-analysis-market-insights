import { useId } from 'react';
import type { ChangeEvent } from 'react';
import type { ReviewField } from '../api/review';
import { fieldLabel } from '../utils/field-label';

export function ReviewFields({ fields, draft, selected, onEdit, onSelect }: {
  fields: ReviewField[];
  draft: Record<string, string>;
  selected?: string;
  onEdit: (field: ReviewField, value: string) => void;
  onSelect: (field: ReviewField) => void;
}) {
  const prefix = useId();
  return <div className="review-field-grid">
    {fields.map((field, index) => {
      const id = `${prefix}-${index}`;
      const label = fieldLabel(field.label);
      const original = field.edited && field.originalValue !== null ? field.originalValue : undefined;
      const state = field.edited ? 'Corrected' : field.originalValue === null ? 'Missing' : undefined;
      const description = [state && `${id}-state`, original !== undefined && `${id}-original`].filter(Boolean).join(' ');
      const input = {
        id, value: draft[field.id] ?? field.value, maxLength: 1000,
        'aria-describedby': description || undefined,
        onChange: (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => onEdit(field, event.currentTarget.value),
      };
      const multiline = field.label === 'line_item_description' || field.label === 'vendor_name';
      return <div key={field.id} className="review-field" data-selected={selected === field.id}
        data-multiline={multiline}>
        <div className="review-field-heading">
          <label htmlFor={id}>{label}</label>
          {field.source && <button type="button" className="review-source-link" aria-pressed={selected === field.id}
            aria-label={`Show source for ${label}, page ${field.source.pageIndex + 1}`}
            onClick={() => onSelect(field)}>Page {field.source.pageIndex + 1}</button>}
          {state && <span className="review-field-state" id={`${id}-state`}>{state}</span>}
        </div>
        {multiline ? <textarea {...input} rows={2} /> : <input {...input} />}
        {original !== undefined && <small id={`${id}-original`}>Original: {original}</small>}
      </div>;
    })}
  </div>;
}
