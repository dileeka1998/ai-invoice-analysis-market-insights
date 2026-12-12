const assert = require('node:assert/strict');
const { test } = require('node:test');
const { randomUUID } = require('node:crypto');
const { InvoiceReviewService } = require('../dist/review/services/invoice-review.service');

function reviewFixture() {
  const extracted = {
    jobId: 'invoice-test', pageCount: 2,
    headerFields: [{
      id: 'h-vendor', label: 'vendor_name', printedLabel: 'Issued By:', value: 'Source Vendor',
      source: { pageIndex: 0, bbox: [0.1, 0.2, 0.3, 0.4] },
    }],
    lineItems: [{ id: 3, fields: [
      { id: 'row-3-price', label: 'line_item_unit_price_gross', value: '22', printedValue: '$22',
        source: { pageIndex: 0, bbox: [0.3, 0.4, 0.5, 0.6] } },
    ] }, { id: 7, fields: [] }],
  };
  // APP-04 snapshots created before custom fields have neither of the new properties.
  let current = { extracted, snapshot: { values: { 'h-vendor': 'Reviewed Vendor' }, addedRows: 0 }, history: [] };
  const service = new InvoiceReviewService({
    async read() { return current; },
    async append(ownerId, jobId, update) {
      const { snapshot, changes } = update(current);
      if (changes.length) {
        current = {
          extracted, snapshot, history: [{
            revision: (current.history[0]?.revision ?? 0) + 1, createdAt: '2026-12-12T00:00:00Z', changes,
          }, ...current.history],
        };
      }
      return current;
    },
  });
  return { service, extracted };
}

test('adds document fields and reusable columns to an existing review, with independent cells and source pages', async () => {
  const { service, extracted } = reviewFixture();
  const old = await service.read('owner', 'invoice-test');
  assert.deepEqual(old.customFields, []);
  assert.equal(old.headerFields[0].value, 'Reviewed Vendor');
  assert.equal(old.headerFields[0].printedLabel, 'Issued By:');
  assert.deepEqual(old.headerFields.map(field => field.label), ['vendor_name']);
  assert.deepEqual(old.lineItems[0].fields.map(field => field.label), ['line_item_unit_price_gross']);
  assert.deepEqual(old.lineItems[1].fields, []);
  assert.equal(old.lineItems[0].fields.find(value => value.id === 'row-3-price').value, '$22');
  assert.equal(extracted.lineItems[0].fields[0].value, '22');

  const adjustment = { id: randomUUID(), printedLabel: 'Discount / Freight (%)', scope: 'document', section: 'Adjustments' };
  const amount = { id: randomUUID(), printedLabel: 'Amount (EUR)', scope: 'line_item' };
  const field = `custom-${adjustment.id}`;
  const cell = `custom-${amount.id}-row-7`;
  const saved = await service.save('owner', 'invoice-test', {
    revision: 0, customFields: [adjustment, amount],
    edits: [{ fieldId: field, value: '0%', sourcePage: 1 }, { fieldId: cell, value: '1 234,56' },
      { fieldId: 'h-vendor', value: 'Updated Vendor' }],
    newRows: [{ description: '', quantity: '', unitPrice: '', amount: '',
      columns: [{ definitionId: amount.id, value: '(12,34)', sourcePage: 0 }] }],
  });

  assert.equal(saved.revision, 1);
  assert.equal(saved.headerFields.find(value => value.id === field).sourcePage, 1);
  assert.equal(saved.lineItems[0].fields.find(value => value.custom?.id === amount.id).value, '');
  assert.equal(saved.lineItems[1].fields.find(value => value.id === cell).value, '1 234,56');
  assert.equal(saved.lineItems[2].fields.find(value => value.custom?.id === amount.id).value, '(12,34)');
  assert.equal(saved.history[0].changes.filter(change => change.event).length, 2);
  assert.equal(saved.history[0].changes.find(change => change.fieldId === 'h-vendor').printedLabel, 'Issued By:');
  assert.equal(extracted.headerFields[0].value, 'Source Vendor');

  const cleared = await service.save('owner', 'invoice-test', {
    revision: 1, edits: [{ fieldId: field, value: '0%', sourcePage: null }], newRows: [],
  });
  assert.equal(cleared.headerFields.find(value => value.id === field).sourcePage, undefined);
  assert.equal(cleared.history[0].changes[0].beforePage, 1);
  assert.equal(cleared.history[0].changes[0].afterPage, null);
});

test('keeps explicitly saved standard fields without suggesting the remaining defaults', async () => {
  const { service } = reviewFixture();
  const corrected = await service.save('owner', 'invoice-test', {
    revision: 0, edits: [{ fieldId: 'manual-header-document_id', value: 'INV-555' }], newRows: [],
  });

  assert.deepEqual(corrected.headerFields.map(field => field.label), ['vendor_name', 'document_id']);
  assert.equal(corrected.headerFields[1].value, 'INV-555');
  assert.equal(corrected.headerFields[1].source, null);
  assert.deepEqual(await service.read('owner', 'invoice-test'), corrected);
});

test('rejects invalid page links, duplicate definitions and changes to OCR provenance atomically', async () => {
  const { service } = reviewFixture();
  const custom = { id: randomUUID(), printedLabel: 'Other total', scope: 'document' };
  await assert.rejects(service.save('owner', 'invoice-test', {
    revision: 0, edits: [{ fieldId: `custom-${custom.id}`, value: '25', sourcePage: 2 }],
    newRows: [], customFields: [custom],
  }), { status: 400 });
  await assert.rejects(service.save('owner', 'invoice-test', {
    revision: 0, edits: [], newRows: [], customFields: [custom, {
      ...custom, id: randomUUID(), printedLabel: ' other total ',
    }],
  }), { status: 400 });
  await assert.rejects(service.save('owner', 'invoice-test', {
    revision: 0, edits: [{ fieldId: 'h-vendor', value: 'New Vendor', sourcePage: 1 }], newRows: [],
  }), { status: 400 });
  const review = await service.read('owner', 'invoice-test');
  assert.equal(review.revision, 0);
  assert.deepEqual(review.customFields, []);
  assert.equal(review.headerFields[0].source.pageIndex, 0);
});
