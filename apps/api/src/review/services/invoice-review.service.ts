import { BadRequestException, ConflictException, Injectable } from '@nestjs/common';
import type { SaveReviewDto } from '../dto/save-review.dto';
import { toInvoiceReview } from '../mappers/invoice-review.mapper';
import { MAX_MANUAL_ROWS } from '../models/invoice-review';
import type { ReviewChange, ReviewField } from '../models/invoice-review';
import { InvoiceReviewRepository } from '../repositories/invoice-review.repository';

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
      const current = toInvoiceReview(extracted, snapshot, history);
      if (input.revision !== current.revision) {
        throw new ConflictException('This invoice has newer changes. Reload the review before saving.');
      }
      if (snapshot.addedRows + input.newRows.length > MAX_MANUAL_ROWS) {
        throw new BadRequestException('This invoice can have up to 100 manually added rows.');
      }

      const currentFields = new Map(current.headerFields.map(field => [field.id, { field, rowId: null as number | null }]));
      for (const row of current.lineItems) {
        for (const field of row.fields) currentFields.set(field.id, { field, rowId: row.id });
      }
      const values = { ...snapshot.values };
      const changes: ReviewChange[] = [];
      function edit(field: ReviewField, rowId: number | null, next: string) {
        const after = next.trim();
        if (after === field.value) return;
        values[field.id] = after;
        changes.push({ fieldId: field.id, label: field.label, rowId, before: field.value || null, after });
      }
      for (const value of input.edits) {
        const existing = currentFields.get(value.fieldId);
        if (!existing) throw new BadRequestException('An edited field does not belong to this invoice.');
        edit(existing.field, existing.rowId, value.value);
      }

      const addedRows = snapshot.addedRows + input.newRows.length;
      const expanded = toInvoiceReview(extracted, { values, addedRows }, history);
      for (const [index, row] of expanded.lineItems.slice(current.lineItems.length).entries()) {
        const { description, quantity, unitPrice, amount } = input.newRows[index];
        const entries = [description, quantity, unitPrice, amount];
        if (!entries.some(value => value.trim())) throw new BadRequestException('Enter a value for each new line item.');
        for (const [column, field] of row.fields.entries()) {
          edit(field, row.id, entries[column]);
        }
      }
      return { snapshot: { values, addedRows }, changes };
    });
    return toInvoiceReview(result.extracted, result.snapshot, result.history);
  }
}
