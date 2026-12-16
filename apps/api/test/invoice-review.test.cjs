const assert = require('node:assert/strict');
const { test } = require('node:test');
const { randomUUID } = require('node:crypto');
const { InvoiceReviewService } = require('../dist/review/services/invoice-review.service');

function reviewFixture({ original = false } = {}) {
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
  let current = {
    extracted, snapshot: { values: original ? {} : { 'h-vendor': 'Reviewed Vendor' }, addedRows: 0 }, history: [],
  };
  const service = new InvoiceReviewService({
    async read() { return current; },
    async append(ownerId, jobId, update) {
      const { snapshot, changes } = update(current);
      if (changes.length) {
        current = {
          extracted, snapshot, history: [{
            revision: (current.history[0]?.revision ?? 0) + 1, actorId: ownerId,
            createdAt: '2026-12-12T00:00:00Z', changes,
          }, ...current.history],
        };
      }
      return current;
    },
  });
  return { service, extracted };
}


test('saves and clears reviewer marks while preserving OCR and page-only evidence', async () => {
  const { service, extracted } = reviewFixture({ original: true });
  const vendor = { pageIndex: 1, bbox: [.2, .3, .6, .45], regions: [[.3, .3, .6, .35], [.2, .4, .32, .45]] };
  const total = { pageIndex: 0, bbox: [.7, .7, .8, .8] };
  const rowMark = { pageIndex: 1, bbox: [.1, .5, .3, .6] };
  const save = (revision, edits, newRows = []) =>
    service.save('owner', 'invoice-test', { revision, edits, newRows, acknowledgeAnalysisWarnings: true });
  for (const invalid of [
    { pageIndex: 2, bbox: vendor.bbox },
    { pageIndex: 0, bbox: [.7, .5, .4, .6] },
    { pageIndex: 0, bbox: [-.1, .5, .4, .6] },
    { ...vendor, regions: [null] },
    { ...vendor, regions: [[.1, .3, .4, .4]] },
  ]) {
    await assert.rejects(save(0, [{ fieldId: 'h-vendor', value: 'Source Vendor', manualSource: invalid }]),
      /Mark a valid area/);
  }
  const marked = await save(0, [
    { fieldId: 'h-vendor', value: 'Source Vendor', manualSource: vendor },
    { fieldId: 'manual-header-amount_total_gross', value: 'USD 22', sourcePage: 1, manualSource: total },
  ], [{ description: 'Paper', quantity: '', unitPrice: '', amount: '',
    sourceMarks: [{ column: 'description', ...rowMark }] }]);
  const field = (review, id) => review.headerFields.find(value => value.id === id);
  assert.deepEqual(field(marked, 'h-vendor').manualSource, vendor);
  assert.deepEqual(field(marked, 'h-vendor').source, extracted.headerFields[0].source);
  assert.deepEqual(field(marked, 'manual-header-amount_total_gross').manualSource, total);
  assert.deepEqual(marked.lineItems.at(-1).fields.find(value => value.label === 'line_item_description').manualSource, rowMark);
  const [vendorChange] = marked.history[0].changes;
  assert.equal(vendorChange.beforeManualSource, null);
  assert.deepEqual(vendorChange.afterManualSource, vendor);

  const verified = await service.verify('owner', 'invoice-test', 1, true, true);
  assert.equal(verified.status, 'verified');
  await assert.rejects(save(2, [{ fieldId: 'h-vendor', value: 'Source Vendor', manualSource: null }]), /Reopen/);
  await service.reopen('owner', 'invoice-test', 2);

  const cleared = await save(3, [
    { fieldId: 'h-vendor', value: 'Source Vendor', manualSource: null },
    { fieldId: 'manual-header-amount_total_gross', value: 'USD 22', manualSource: null },
  ]);
  assert.equal(field(cleared, 'h-vendor').manualSource, undefined);
  assert.deepEqual(field(cleared, 'h-vendor').source, extracted.headerFields[0].source);
  assert.equal(field(cleared, 'manual-header-amount_total_gross').sourcePage, 1);
  assert.deepEqual(cleared.history[0].changes[0].beforeManualSource, vendor);
  assert.equal(cleared.history[0].changes[0].afterManualSource, null);
});

test('adds document fields and reusable columns to an existing review, with independent cells and source pages', async () => {
  const { service, extracted } = reviewFixture();
  const old = await service.read('owner', 'invoice-test');
  assert.deepEqual(old.customFields, []);
  assert.equal(old.headerFields[0].value, 'Reviewed Vendor');
  assert.equal(old.headerFields[0].printedLabel, 'Issued By:');
  assert.deepEqual(old.headerFields.map(field => field.label), ['vendor_name', 'date_issue', 'amount_total_gross', 'invoice_currency', 'terms_and_conditions']);
  assert.equal(old.lineItems[0].fields.length, 4);
  assert.equal(old.lineItems[1].fields.length, 4);
  assert.ok(old.lineItems[1].fields.every(field => field.value === ''));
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

  const documentId = corrected.headerFields.find(field => field.label === 'document_id');
  assert.equal(documentId.value, 'INV-555');
  assert.equal(documentId.source, null);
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

test('verifies a saved revision, locks edits, and retains verification and reopen events', async () => {
  const { service, extracted } = reviewFixture({ original: true });
  const owner = 'owner';
  const job = 'invoice-test';
  const save = (revision, value) => service.save(owner, job, {
    revision, edits: [{ fieldId: 'row-3-price', value }], newRows: [],
  });

  assert.equal((await service.read(owner, job)).status, 'extracted');
  await assert.rejects(service.reopen(owner, job, 0), { status: 400 });
  await assert.rejects(service.verify(owner, job, 0), { status: 400, message: /explicit currency code/ });
  const corrected = await save(0, 'USD 22');
  assert.equal(corrected.status, 'corrected');
  await assert.rejects(service.verify(owner, job, 0), { status: 409 });

  const verified = await service.verify(owner, job, 1);
  assert.equal(verified.status, 'verified');
  assert.deepEqual(verified.verification, { revision: 2, actorId: owner, verifiedAt: '2026-12-12T00:00:00Z' });
  assert.deepEqual(verified.history[0].changes, [{ event: 'verified' }]);
  assert.deepEqual(await service.verify(owner, job, 2), verified);
  await assert.rejects(save(2, 'USD 23'), { status: 409, message: /Reopen/ });
  await assert.rejects(service.reopen(owner, job, 1), { status: 409 });

  const reopened = await service.reopen(owner, job, 2);
  assert.equal(reopened.status, 'corrected');
  assert.equal(reopened.verification, null);
  assert.deepEqual(reopened.history[0].changes, [{ event: 'reopened' }]);
  assert.equal(reopened.history[1].revision, verified.verification.revision);
  await save(3, 'USD 23');
  const reverified = await service.verify(owner, job, 4);
  assert.equal(reverified.verification.revision, 5);
  assert.deepEqual(reverified.history.map(({ revision }) => revision), [5, 4, 3, 2, 1]);
  assert.equal(extracted.lineItems[0].fields[0].value, '22');
});

test('requires source evidence and accepts a source-linked invoice currency and manual row', async () => {
  const { service } = reviewFixture({ original: true });
  const owner = 'owner';
  const job = 'invoice-test';
  const currency = { id: randomUUID(), printedLabel: 'Currency', scope: 'document' };
  const fieldId = `custom-${currency.id}`;
  const row = { description: 'Packing', quantity: '1', unitPrice: '2.50', amount: '2.50', sourcePage: 1 };
  const saved = await service.save(owner, job, {
    revision: 0, edits: [{ fieldId, value: 'USD' }], customFields: [currency], newRows: [row],
  });
  assert.deepEqual(saved.lineItems.at(-1).fields.map(field => field.sourcePage), [1, 1, 1, 1]);
  await assert.rejects(service.verify(owner, job, 1), { status: 400, message: /Link each populated manual value/ });
  await service.save(owner, job, { revision: 1, edits: [{ fieldId, value: 'USD', sourcePage: 0 }], newRows: [] });
  assert.equal((await service.verify(owner, job, 2)).status, 'verified');
});

test('honors the printed currency scope of an extracted currency field', async () => {
  const { service, extracted } = reviewFixture({ original: true });
  const currency = {
    id: 'h-currency', label: 'currency_code_amount_due', value: 'USD',
    source: { pageIndex: 0, bbox: [0.6, 0.2, 0.7, 0.3] },
  };
  extracted.headerFields.push(currency);

  await assert.rejects(service.verify('owner', 'invoice-test', 0), { status: 400, message: /explicit currency code/ });
  currency.printedLabel = 'Currency:';
  const verified = await service.verify('owner', 'invoice-test', 0);
  assert.equal(verified.status, 'verified');
  assert.equal(verified.lineItems[0].fields[0].value, '$22');
});

test('records explicit verification with unresolved currency and clears it on re-verification', async () => {
  const { service } = reviewFixture({ original: true });
  const owner = 'owner';
  const job = 'invoice-test';
  await assert.rejects(service.verify(owner, job, 0), error => error.getResponse().code === 'CURRENCY_UNRESOLVED');
  const verified = await service.verify(owner, job, 0, true);
  assert.equal(verified.verification.currencyUnresolved, true);
  assert.deepEqual(verified.history[0].changes, [{ event: 'verified', currencyUnresolved: true }]);
  await service.reopen(owner, job, 1);
  await service.save(owner, job, { revision: 2, edits: [{ fieldId: 'row-3-price', value: 'USD 22' }], newRows: [] });
  const resolved = await service.verify(owner, job, 3);
  assert.equal(resolved.verification.currencyUnresolved, undefined);
  assert.equal(resolved.history.at(-1).changes[0].currencyUnresolved, true);
});

test('provides missing-value guidance and recognizes a manually added grand total', async () => {
  const { service } = reviewFixture({ original: true });
  const initial = await service.read('owner', 'invoice-test');
  assert.deepEqual(initial.guidance.missingAnalysisFields, ['Invoice date', 'Grand total', 'Currency']);
  const total = { id: randomUUID(), printedLabel: 'Grand total', scope: 'document' };
  const corrected = await service.save('owner', 'invoice-test', {
    revision: 0, customFields: [total], newRows: [], edits: [{ fieldId: `custom-${total.id}`, value: '22', sourcePage: 0 }],
  });
  assert.deepEqual(corrected.guidance.missingAnalysisFields, ['Invoice date', 'Currency']);
  assert.ok(!corrected.headerFields.some(field => field.label === 'amount_total_gross'));
});

test('warns before saving or verifying missing analysis fields and proceeds after acknowledgement', async () => {
  const { service } = reviewFixture({ original: true });
  const owner = 'owner';
  const job = 'invoice-test';
  const input = { revision: 0, acknowledgeAnalysisWarnings: false, newRows: [], edits: [
    { fieldId: 'manual-header-amount_total_gross', value: '22', sourcePage: 0 },
  ] };
  const warning = error => error.getResponse().code === 'ANALYSIS_FIELDS_INCOMPLETE'
    && error.getResponse().message === 'Still missing: Invoice date, Currency.';
  await assert.rejects(service.save(owner, job, input), warning);
  assert.equal((await service.read(owner, job)).revision, 0);
  const saved = await service.save(owner, job, { ...input, acknowledgeAnalysisWarnings: true });
  await assert.rejects(service.verify(owner, job, saved.revision, false, false), warning);
  const verified = await service.verify(owner, job, saved.revision, false, true);
  assert.equal(verified.verification.currencyUnresolved, true);
});

test('saves multiline terms with source evidence and leaves them optional for analysis', async () => {
  const { service } = reviewFixture({ original: true });
  const initial = await service.read('owner', 'invoice-test');
  const terms = initial.headerFields.find(field => field.label === 'terms_and_conditions');
  assert.equal(terms.value, '');
  assert.ok(!initial.guidance.missingAnalysisFields.includes('Terms and conditions'));
  const value = 'Pay within 30 days.\nLate payments may incur interest.';
  const saved = await service.save('owner', 'invoice-test', {
    revision: 0, edits: [{ fieldId: terms.id, value, sourcePage: 1 }], newRows: [],
  });
  const edited = saved.headerFields.find(field => field.id === terms.id);
  assert.equal(edited.value, value);
  assert.equal(edited.sourcePage, 1);
  assert.equal(saved.history[0].changes[0].after, value);
});
