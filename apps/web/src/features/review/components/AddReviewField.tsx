import { useId, useState } from 'react';
import type { CustomFieldDefinition } from '../api/review';

export function AddReviewField({ scope, disabled, saving, pending, onAdd, onRemove }: {
  scope: CustomFieldDefinition['scope'];
  disabled: boolean;
  saving: boolean;
  pending: CustomFieldDefinition[];
  onAdd: (field: CustomFieldDefinition) => void;
  onRemove: (id: string) => void;
}) {
  const id = useId();
  const [label, setLabel] = useState('');
  const [section, setSection] = useState('');
  const isColumn = scope === 'line_item';
  function add() {
    if (!label.trim() || disabled) return;
    onAdd({
      id: crypto.randomUUID(), printedLabel: label.trim(), scope,
      ...(section.trim() && !isColumn ? { section: section.trim() } : {}),
    });
    setLabel('');
    setSection('');
  }

  return <details className="review-add-field">
    <summary>{isColumn ? 'Add line-item column' : 'Add invoice field'}</summary>
    <div className="review-add-field-controls" onKeyDown={event => {
      if (event.key === 'Enter' && !event.nativeEvent.isComposing && event.target instanceof HTMLInputElement) {
        event.preventDefault();
        add();
      }
    }}>
      <label htmlFor={id}>Printed label
        <input id={id} value={label} maxLength={100} disabled={disabled}
          onChange={event => setLabel(event.currentTarget.value)} />
      </label>
      {!isColumn && <label htmlFor={`${id}-section`}>Section (optional)
        <input id={`${id}-section`} value={section} maxLength={80} disabled={disabled}
          onChange={event => setSection(event.currentTarget.value)} />
      </label>}
      <button type="button" className="secondary" disabled={disabled || !label.trim()} onClick={add}>
        {isColumn ? 'Add column' : 'Add field'}
      </button>
    </div>
    {pending.length > 0 && <ul className="review-pending-fields">
      {pending.map(field => <li key={field.id}>
        <span>{field.printedLabel}</span>
        <button className="review-source-link" type="button" aria-label={`Remove draft ${field.printedLabel}`}
          disabled={saving} onClick={() => onRemove(field.id)}>Remove</button>
      </li>)}
    </ul>}
  </details>;
}
