import { BadRequestException, ConflictException, Injectable, ServiceUnavailableException } from '@nestjs/common';
import type { SaveReviewDto } from '../dto/save-review.dto';
import { customFieldId, rowLabels, toInvoiceReview } from '../mappers/invoice-review.mapper';
import { MAX_CUSTOM_FIELDS, MAX_MANUAL_ROWS, standardRowValues } from '../models/invoice-review';
import type { CustomFieldDefinition, ReviewChange, ReviewField, SourceMark } from '../models/invoice-review';
import { InvoiceReviewRepository } from '../repositories/invoice-review.repository';
import { requireAnalysisConfirmation, requireVerifiableFields } from '../utils/verification';

function definitionKey(field: CustomFieldDefinition) {
  const label = field.printedLabel.normalize('NFKC').toLowerCase();
  const section = field.section?.normalize('NFKC').toLowerCase() ?? '';
  return JSON.stringify([field.scope, section, label]);
}

function requireCurrentRevision(requested: number, current: number) {
  if (requested !== current) {
    throw new ConflictException('This invoice has newer changes. Reload the review and try again.');
  }
}

function validBox(box: SourceMark['bbox']) {
  return Array.isArray(box) && box.length === 4 && box.every(value => Number.isFinite(value) && value >= 0 && value <= 1)
    && box[0] < box[2] && box[1] < box[3];
}

function validateMark(mark: SourceMark, pageCount: number): SourceMark {
  if (!Number.isInteger(mark.pageIndex) || mark.pageIndex < 0 || mark.pageIndex >= pageCount || !validBox(mark.bbox)
      || (mark.regions && !mark.regions.every(box => validBox(box)
        && box[0] >= mark.bbox[0] && box[1] >= mark.bbox[1] && box[2] <= mark.bbox[2] && box[3] <= mark.bbox[3]))) {
    throw new BadRequestException('Mark a valid area on a page of this invoice.');
  }
  return { pageIndex: mark.pageIndex, bbox: [...mark.bbox], ...(mark.regions ? { regions: mark.regions } : {}) };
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

  async sourceText(ownerId: string, jobId: string, page: unknown, region: unknown) {
    if (typeof page !== 'string' || !/^(?:0|[1-9][0-9]?)$/.test(page) || Number(page) > 24
        || (region !== undefined && (typeof region !== 'string' || region.length > 100
          || !validBox(region.split(',').map(Number) as SourceMark['bbox'])))) {
      throw new BadRequestException('Choose a valid page or area of this invoice.');
    }
    const source = await this.reviews.source(ownerId, jobId);
    const worker = process.env.REVIEW_OCR_URL;
    if (!worker) throw new ServiceUnavailableException('Text selection is temporarily unavailable.');
    const query = new URLSearchParams({ page });
    if (typeof region === 'string') query.set('region', region);
    try {
      const result = await fetch(new URL(`/source-text?${query}`, worker), {
        method: 'POST', body: new Uint8Array(source.content),
        headers: { 'Content-Type': source.mediaType }, signal: AbortSignal.timeout(22000),
      });
      if (result.ok) return await result.json() as unknown;
    } catch {
      // The source image and area marking are available independently of OCR.
    }
    throw new ServiceUnavailableException('Text selection is temporarily unavailable.');
  }

  async verify(ownerId: string, jobId: string, revision: number, allowUnresolvedCurrency = false,
    acknowledgeAnalysisWarnings?: boolean) {
    const result = await this.reviews.append(ownerId, jobId, ({ extracted, snapshot, history }) => {
      requireCurrentRevision(revision, history[0]?.revision ?? 0);
      if (snapshot.status === 'verified') return { snapshot, changes: [] };
      const review = toInvoiceReview(extracted, snapshot, history);
      requireAnalysisConfirmation(review, acknowledgeAnalysisWarnings);
      const unresolved = requireVerifiableFields(review, allowUnresolvedCurrency || acknowledgeAnalysisWarnings === true);
      const currency = unresolved ? { currencyUnresolved: true as const } : {};
      return { snapshot: { ...snapshot, status: 'verified', ...currency }, changes: [{ event: 'verified', ...currency }] };
    });
    return toInvoiceReview(result.extracted, result.snapshot, result.history);
  }

  async reopen(ownerId: string, jobId: string, revision: number) {
    const result = await this.reviews.append(ownerId, jobId, ({ snapshot, history }) => {
      requireCurrentRevision(revision, history[0]?.revision ?? 0);
      if (snapshot.status !== 'verified') throw new BadRequestException('Only a verified invoice can be reopened.');
      return { snapshot: { ...snapshot, status: 'corrected', currencyUnresolved: undefined }, changes: [{ event: 'reopened' }] };
    });
    return toInvoiceReview(result.extracted, result.snapshot, result.history);
  }

  async save(ownerId: string, jobId: string, input: SaveReviewDto) {
    const result = await this.reviews.append(ownerId, jobId, ({ extracted, snapshot, history }) => {
      requireCurrentRevision(input.revision, history[0]?.revision ?? 0);
      if (snapshot.status === 'verified') throw new ConflictException('Reopen the verified invoice before saving changes.');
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
      const manualSources = { ...snapshot.manualSources };
      const current = toInvoiceReview(extracted, { ...snapshot, customFields }, history, true);
      const currentFields = new Map(current.headerFields.map(field => [field.id, { field, rowId: null as number | null }]));
      for (const row of current.lineItems) {
        for (const field of row.fields) currentFields.set(field.id, { field, rowId: row.id });
      }
      function edit(field: ReviewField, rowId: number | null, next: string, page?: number | null,
        mark?: SourceMark | null) {
        const after = next.trim();
        const oldPage = field.sourcePage ?? null;
        const sourceChanged = page !== undefined && page !== oldPage;
        if (page !== undefined && (field.source || (page !== null && page >= extracted.pageCount))) {
          throw new BadRequestException('Use a page from this invoice for a field without an OCR source.');
        }
        const oldMark = field.manualSource ?? null;
        const nextMark = mark ? validateMark(mark, extracted.pageCount) : mark;
        const markChanged = nextMark !== undefined && JSON.stringify(nextMark) !== JSON.stringify(oldMark);
        if (after === field.value && !sourceChanged && !markChanged) return;
        if (markChanged && nextMark) manualSources[field.id] = nextMark;
        else if (markChanged) delete manualSources[field.id];
        if (after !== field.value) values[field.id] = after;
        if (page === null) delete sourcePages[field.id];
        else if (page !== undefined) sourcePages[field.id] = page;
        changes.push({
          fieldId: field.id, label: field.label, printedLabel: field.printedLabel, rowId,
          before: field.value || null, after,
          ...(sourceChanged ? { beforePage: oldPage, afterPage: page } : {}),
          ...(markChanged ? { beforeManualSource: oldMark, afterManualSource: nextMark } : {}),
        });
      }
      for (const value of input.edits) {
        const existing = currentFields.get(value.fieldId);
        if (!existing) throw new BadRequestException('An edited field does not belong to this invoice.');
        edit(existing.field, existing.rowId, value.value, value.sourcePage, value.manualSource);
      }

      const expanded = toInvoiceReview(extracted, { values, addedRows, customFields, sourcePages, manualSources }, history, true);
      for (const [index, row] of expanded.lineItems.slice(current.lineItems.length).entries()) {
        const { description, quantity, unitPrice, amount, sourcePage, columns = [], sourceMarks = [] } = input.newRows[index];
        const entries = [description, quantity, unitPrice, amount];
        if (![...entries, ...columns.map(cell => cell.value)].some(value => value.trim())) {
          throw new BadRequestException('Enter a value for each new line item.');
        }
        const cells = new Map(row.fields.map(field => [field.id, field]));
        for (const [column, label] of rowLabels.entries()) {
          const value = entries[column];
          edit(cells.get(`manual-row-${row.id}-${label}`)!, row.id, value, value.trim() ? sourcePage : undefined,
            sourceMarks.find(mark => mark.column === standardRowValues[column]));
        }
        for (const cell of columns) {
          const field = cells.get(customFieldId(cell.definitionId, row.id));
          if (!field) throw new BadRequestException('A new row contains an unknown additional column.');
          edit(field, row.id, cell.value, cell.sourcePage, cell.manualSource);
        }
      }
      const next = { values, addedRows, customFields, sourcePages, manualSources, status: 'corrected' as const };
      if (changes.length) requireAnalysisConfirmation(toInvoiceReview(extracted, next, history), input.acknowledgeAnalysisWarnings);
      return { snapshot: next, changes };
    });
    return toInvoiceReview(result.extracted, result.snapshot, result.history);
  }
}
