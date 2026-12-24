require('reflect-metadata');
const assert = require('node:assert/strict');
const { test } = require('node:test');
const { issueDate, project, normalizedRows } = require('../dist/invoices/mappers/verified-invoice.js');
const { verifiedSummary } = require('../dist/invoices/services/verified-summary.js');
const { InvoicesService } = require('../dist/invoices/services/invoices.service.js');

const field = (label, value, id = label) => ({ id, label, value, source: { pageIndex: 0 } });
function source(id, total = '0.10', currency = 'USD', supplier = 'North Paper') {
  return {
    id, filename: id + '.pdf', revision: 2, verifiedAt: new Date('2026-01-01T12:00:00Z'),
    headerFields: [field('vendor_name', supplier), field('document_id', '0012'), field('date_issue', '12/15/2026'),
      field('amount_total_gross', total), field('invoice_currency', currency)],
    lineItems: [], snapshot: { status: 'verified', values: {}, addedRows: 0 },
  };
}
const query = { page: 1, pageSize: 5 };

test('uses corrected values and original row IDs, retaining custom and manually added fields', () => {
  const row = source('a');
  row.headerFields = row.headerFields.filter(f => f.label !== 'amount_total_gross');
  row.lineItems = [{ id: 7, fields: [field('line_item_description', 'Paper'), field('line_item_quantity', '2'),
    field('line_item_unit_price_gross', '5'), field('line_item_currency', 'EUR')] }];
  row.snapshot = { status: 'verified', addedRows: 1,
    customFields: [{ id: 'total', printedLabel: 'Grand total', scope: 'document' }],
    values: { 'custom-total': 'USD 1,234.56', vendor_name: '  City   Paper ', line_item_quantity: '1.25',
      'manual-row-8-line_item_description': 'Ink', 'manual-row-8-line_item_amount_gross': '0' } };
  const record = project(row);
  assert.equal(record.invoice.supplier, 'City Paper');
  assert.equal(record.invoice.amount, '1234.56');
  assert.equal(record.totalFieldId, 'custom-total');
  assert.equal(record.invoice.number, '0012');
  assert.equal(record.invoice.issuedOn, '2026-12-15');
  const items = normalizedRows(record);
  assert.deepEqual(items.map(item => [item.id, item.quantity, item.amount, item.currency]),
    [[7, '1.25', null, 'EUR'], [8, null, '0', 'USD']]);
  assert.equal(items[1].description, 'Ink');
  assert.equal(row.headerFields[0].value, 'North Paper');
});

test('preserves competing values and additional fields without assigning a guessed description', () => {
  const row = source('a');
  row.lineItems = [{ id: 4, fields: [field('line_item_description', 'Blue'), field('line_item_description', 'Red', 'd2'),
    field('line_item_code', '007'), field('line_item_quantity', 'x3')] }];
  const [item] = normalizedRows(project(row));
  assert.equal(item.description, null);
  assert.equal(item.quantity, null);
  assert.deepEqual(item.otherFields.map(f => f.value), ['Blue', 'Red', '007', 'x3']);
});

test('requires unambiguous, real calendar dates', () => {
  assert.equal(issueDate('2/10/2020'), null);
  assert.equal(issueDate('2023-02-29'), null);
  assert.equal(issueDate('2024-02-29'), '2024-02-29');
  assert.equal(issueDate('14 December 2026'), '2026-12-14');
  assert.equal(issueDate('Dec 14, 2026'), '2026-12-14');
  assert.equal(issueDate('31/12/2026'), '2026-12-31');
});

test('keeps incomplete and conflicting records visible without adding them to totals', () => {
  const due = source('due', '');
  due.headerFields.push(field('amount_due', '20.00'), field('amount_total_net', '10.00'));
  const missing = source('missing');
  missing.snapshot.values = { vendor_name: '', date_issue: '01/03/2026' };
  const conflict = source('conflict');
  conflict.headerFields.push(field('amount_total_gross', '123', 'other'));
  assert.equal(project(conflict).totalFieldId, undefined);
  const unresolved = source('unresolved');
  unresolved.snapshot.currencyUnresolved = true;
  const data = [due, missing, conflict, unresolved, source('invalid', '1e5'), source('mismatch', 'EUR 12'),
    source('ambiguous', '$25', ''), source('foreign', '€10', 'USD')];
  const result = verifiedSummary(data, { ...query, eligibility: 'excluded', pageSize: 10 });
  assert.equal(result.total, data.length);
  assert.deepEqual(result.items[1].issues, ['Supplier', 'Issue date']);
  assert.equal(result.items[0].amount, null);
  assert.deepEqual(result.groups, []);
  assert.equal(verifiedSummary(data, { ...query, eligibility: 'included' }).total, 0);
});

test('supplier summaries use all filtered pages, exact signed decimals and separate currencies', () => {
  const data = [...Array.from({ length: 6 }, (_, id) => source(String(id))), source('b', '0.20', 'usd', 'NORTH  PAPER'),
    source('c', '-0.15'), source('d', '9007199254740993.123456', 'EUR'), source('e', '0.01', 'EUR')];
  const result = verifiedSummary(data, { ...query, page: 2, from: '2026-12-15', to: '2026-12-15' });
  assert.equal(result.items.length, 5);
  assert.deepEqual(result.groups.map(g => [g.currency, g.total, g.count]),
    [['EUR', '9007199254740993.133456', 2], ['USD', '0.65', 8]]);
  const drill = verifiedSummary(data, { ...query, supplier: 'North Paper', currency: 'EUR', eligibility: 'included' });
  assert.deepEqual(drill.items.map(item => item.id), ['d', 'e']);
  assert.equal(verifiedSummary(data, { ...query, search: 'B.PDF' }).total, 1);
  assert.equal(verifiedSummary(data, { ...query, from: '2026-12-16' }).total, 0);
  assert.throws(() => verifiedSummary(data, { ...query, from: '2026-01-02', to: '2026-01-01' }));
});

test('reopening removes list, supplier and detail access until reverified', async () => {
  const row = source('job');
  const service = new InvoicesService({ verified: async (owner, { id } = {}) =>
    owner === 'alice' && (!id || id === row.id) ? [row] : [] });
  assert.equal((await service.verified('alice', query)).included, 1);
  assert.equal((await service.verified('bob', query)).total, 0);
  await assert.rejects(() => service.verifiedDetail('bob', 'job'), /unavailable/);
  row.snapshot.status = 'corrected';
  assert.deepEqual((await service.verified('alice', query)).groups, []);
  await assert.rejects(() => service.verifiedDetail('alice', 'job'), /unavailable/);
  row.snapshot.status = 'verified';
  row.snapshot.values = { amount_total_gross: '9.70' };
  assert.equal((await service.verified('alice', query)).groups[0].total, '9.70');
});
