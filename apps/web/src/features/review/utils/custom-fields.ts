import type { CustomFieldDefinition, ReviewField } from '../api/review';

export function pendingField(definition: CustomFieldDefinition, rowId?: number): ReviewField {
  const base = `custom-${definition.id}`;
  return {
    id: rowId === undefined ? base : `${base}-row-${rowId}`,
    label: definition.printedLabel,
    value: '',
    originalValue: null,
    source: null,
    edited: false,
    custom: definition,
  };
}

export function fieldsBySection(fields: ReviewField[]) {
  const sections = new Map<string, ReviewField[]>();
  for (const field of fields) {
    const heading = field.custom?.section || 'Additional invoice fields';
    const section = sections.get(heading) ?? [];
    section.push(field);
    sections.set(heading, section);
  }
  return sections;
}
