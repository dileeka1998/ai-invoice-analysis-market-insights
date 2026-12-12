import { BadRequestException, ConflictException, Injectable } from '@nestjs/common';
import type { SaveReviewDto } from '../dto/save-review.dto';
import { customFieldId, rowLabels, toInvoiceReview } from '../mappers/invoice-review.mapper';
import { MAX_CUSTOM_FIELDS, MAX_MANUAL_ROWS } from '../models/invoice-review';
import type { CustomFieldDefinition, ReviewChange, ReviewField } from '../models/invoice-review';
import { InvoiceReviewRepository } from '../repositories/invoice-review.repository';

function definitionKey(field: CustomFieldDefinition) {
  const label = field.printedLabel.normalize('NFKC').toLowerCase();
  const section = field.section?.normalize('NFKC').toLowerCase() ?? '';
  return JSON.stringify([field.scope, section, label]);
}

@Injectable()
export class InvoiceReviewService {
  constructor(private readonly reviews: InvoiceReviewRepository) {}

  async read(ownerId: string, jobId: string) {
    const { extracted, snapshot, history } = await this.reviews.read(ownerId, jobId);
    return toInvoiceReview(extracted, snapshot, history);
  }

  source(ownerId: string, jobId: string) {
    return this.reviews.source(ownerId, jobId);
  }

  async save(ownerId: string, jobId: string, input: SaveReviewDto) {
    const result = await this.reviews.append(ownerId, jobId, ({ extracted, snapshot, history }) => {
      if (input.revision !== (history[0]?.revision ?? 0)) {
        throw new ConflictException('This invoice has newer changes. Reload the review before saving.');
      }
      const addedRows = snapshot.addedRows + input.newRows.length;
      if (addedRows > MAX_MANUAL_ROWS) {
        throw new BadRequestException('This invoice can have up to 100 manually added rows.');
      }

      const customFields = [...(snapshot.customFields ?? [])];
      const pending = input.customFields ?? [];
      if (customFields.length + pending.length > MAX_CUSTOM_FIELDS) {
        throw new BadRequestException('This invoice can have up to 40 additional fields and columns.');
      }
      const labels = new Set(customFields.map(definitionKey));
      const ids = new Set(customFields.map(field => field.id.toLowerCase()));
      const changes: ReviewChange[] = [];
      for (const field of pending) {
        const definition = {
          ...field,
          printedLabel: field.printedLabel.trim(),
          section: field.scope === 'document' ? field.section?.trim() || undefined : undefined,
        };
        if (!definition.printedLabel) throw new BadRequestException('Enter a printed label for each additional field.');
        const key = definitionKey(definition);
        if (labels.has(key) || ids.has(definition.id.toLowerCase())) {
          throw new BadRequestException('Additional labels must be unique within a section or the line-item table.');
        }
        labels.add(key);
        ids.add(definition.id.toLowerCase());
        customFields.push(definition);
        changes.push({
          fieldId: customFieldId(definition.id), label: definition.printedLabel, rowId: null,
          before: null, after: definition.printedLabel,
          event: definition.scope === 'document' ? 'field_added' : 'column_added',
        });
      }

      const values = { ...snapshot.values };
      const sourcePages = { ...snapshot.sourcePages };
      const current = toInvoiceReview(extracted, { ...snapshot, customFields }, history, true);
      const currentFields = new Map(current.headerFields.map(field => [field.id, { field, rowId: null as number | null }]));
      for (const row of current.lineItems) {
        for (const field of row.fields) currentFields.set(field.id, { field, rowId: row.id });
      }
      function edit(field: ReviewField, rowId: number | null, next: string, page?: number | null) {
        const after = next.trim();
        const oldPage = field.sourcePage ?? null;
        const sourceChanged = page !== undefined && page !== oldPage;
        if (page !== undefined && (field.source || (page !== null && page >= extracted.pageCount))) {
          throw new BadRequestException('Use a page from this invoice for a field without an OCR source.');
        }
        if (after === field.value && !sourceChanged) return;
        if (after !== field.value) values[field.id] = after;
        if (page === null) delete sourcePages[field.id];
        else if (page !== undefined) sourcePages[field.id] = page;
        changes.push({
          fieldId: field.id, label: field.label, printedLabel: field.printedLabel, rowId,
          before: field.value || null, after,
          ...(sourceChanged ? { beforePage: oldPage, afterPage: page } : {}),
        });
      }
      for (const value of input.edits) {
        const existing = currentFields.get(value.fieldId);
        if (!existing) throw new BadRequestException('An edited field does not belong to this invoice.');
        edit(existing.field, existing.rowId, value.value, value.sourcePage);
      }

      const expanded = toInvoiceReview(extracted, { values, addedRows, customFields, sourcePages }, history, true);
      for (const [index, row] of expanded.lineItems.slice(current.lineItems.length).entries()) {
        const { description, quantity, unitPrice, amount, columns = [] } = input.newRows[index];
        const entries = [description, quantity, unitPrice, amount];
        if (![...entries, ...columns.map(cell => cell.value)].some(value => value.trim())) {
          throw new BadRequestException('Enter a value for each new line item.');
        }
        const cells = new Map(row.fields.map(field => [field.id, field]));
        for (const [column, label] of rowLabels.entries()) {
          edit(cells.get(`manual-row-${row.id}-${label}`)!, row.id, entries[column]);
        }
        for (const cell of columns) {
          const field = cells.get(customFieldId(cell.definitionId, row.id));
          if (!field) throw new BadRequestException('A new row contains an unknown additional column.');
          edit(field, row.id, cell.value, cell.sourcePage);
        }
      }
      return { snapshot: { values, addedRows, customFields, sourcePages }, changes };
    });
    return toInvoiceReview(result.extracted, result.snapshot, result.history);
  }
}
