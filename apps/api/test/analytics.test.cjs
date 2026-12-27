require('reflect-metadata');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { AnalyticsService } = require('../dist/invoices/services/analytics.service.js');
const { verifiedSummary } = require('../dist/invoices/services/verified-summary.js');
const { WorkspaceService } = require('../dist/invoices/workspaces/workspace.service.js');
const { MemoryWorkspaces } = require('../dist/invoices/workspaces/workspace.repository.js');
const { renderReport } = require('../dist/invoices/workspaces/report.js');

const field = (label, value) => ({ id: label, label, value, source: { pageIndex: 0 } });
const invoice = (id, date, total, currency = 'USD', vendor = 'Bright Paper') => ({
  id, filename: 'private.pdf', revision: 3, verifiedAt: new Date('2026-03-01T12:00:00Z'),
  snapshot: { status: 'verified', values: {}, addedRows: 0 },
  headerFields: [field('vendor_name', vendor), field('date_issue', date),
    field('amount_total_gross', total), field('invoice_currency', currency)],
  lineItems: [],
});
function engine(records) {
  return new AnalyticsService({
    async verified(ownerId, options) {
      return ownerId === 'alice' ? records.map(r => options.includeLineItems ? r : { ...r, lineItems: [] }) : [];
    },
  });
}

test('saved reports preserve exact totals, selected series and panel order after verification changes', async () => {
  const paper = invoice('a', '2026-01-31', '9007199254740993.000001', 'USD', 'A & B');
  paper.lineItems = ['pack', 'piece'].map((unit, id) => ({ id, fields: [
    field('line_item_description', 'Paper <A4>'), field('line_item_units_of_measure', unit),
    field('line_item_unit_price_gross', id ? '0.03125' : '800.27'),
  ] }));
  const api = engine([paper, invoice('b', '2026-02-01', '-1', 'EUR')]);
  const service = new WorkspaceService(new MemoryWorkspaces(), api);
  const filters = { from: '2026-01-01', to: '2026-02-28' };
  const { version } = await api.dashboard('alice', filters);
  const body = { name: 'Quarter', filters, version, table: false, layout: ['UnitPrices', 'SupplierSpend'],
    series: JSON.stringify(['Paper <A4>', 'A & B', 'piece', 'USD']) };
  const item = await service.save('alice', body);
  const defaultSeries = await service.save('alice', { ...body, series: '' });
  assert.notEqual(item.id, defaultSeries.id);
  assert.equal(JSON.parse(defaultSeries.snapshot.series)[2], 'pack');
  await assert.rejects(service.save('alice', { ...body, filters: {} }), { status: 409 });
  paper.snapshot.status = 'corrected';
  await assert.rejects(service.save('alice', body), { status: 409 });
  const reopened = await service.open('alice', item.id);
  assert.deepEqual(reopened.snapshot, item.snapshot);
  const html = renderReport(reopened);
  assert.ok(html.includes('USD 9,007,199,254,740,993.000001'));
  assert.ok(html.includes('EUR -1.00'));
  assert.ok(html.includes('USD 0.03125'));
  assert.ok(!html.includes('800.27'));
  assert.ok(html.includes('Paper &lt;A4&gt;'));
  assert.ok(html.includes('A &amp; B'));
  assert.ok(html.indexOf('Unit prices') < html.indexOf('Spending by supplier'));
  assert.ok(!html.includes('Monthly spending'));
  assert.equal(renderReport(item), html);
});

test('dashboard reconciles verified spending, volume, row currency and coverage without disclosing source records', async () => {
  const records = [
    invoice('a', '2026-01-31', '9007199254740993.000001'), invoice('b', '2026-02-01', '-1'),
    invoice('c', '2026-02-14', '0', 'EUR', 'Ink'), invoice('d', '2026-02-14', '', '', ''),
    invoice('e', '', '2', 'JPY', 'Reopened'),
  ];
  records[4].snapshot.status = 'corrected';
  records[0].lineItems = [{ id: 1, fields: [field('line_item_description', 'Ink'),
    field('line_item_units_of_measure', 'box'), field('line_item_unit_price_gross', '0.055'),
    field('line_item_currency', 'GBP')] }];
  const api = engine(records);
  const result = await api.dashboard('alice', {});
  assert.equal(result.verified, 4);
  assert.deepEqual(result.suppliers, ['Bright Paper', 'Ink']);
  assert.deepEqual(result.currencies, ['EUR', 'GBP', 'USD']);
  assert.deepEqual(result.totals, [{ currency: 'EUR', total: '0.00', sources: [{ id: 'c', revision: 3 }] },
    { currency: 'USD', total: '9007199254740992.000001', sources: [{ id: 'a', revision: 3 }, { id: 'b', revision: 3 }] }]);
  assert.deepEqual(result.excluded.spending, { count: 1, reasons: { Supplier: 1, 'Grand total': 1, Currency: 1 } });
  assert.equal(result.excluded.prices.count, 3);
  assert.equal(JSON.stringify(result).includes('private.pdf'), false);
  for (const [key, metric, fieldName] of [['monthly', 'monthly-spend', 'month'], ['bySupplier', 'supplier-spend', 'supplier']]) {
    const report = await api.report('alice', { metric });
    assert.deepEqual(result[key], report.points.map(p =>
      ({ label: p[fieldName], total: p.total, count: p.sources.length, currency: p.currency, sources: p.sources })));
  }
  assert.deepEqual(result.volume, (await api.report('alice', { metric: 'invoice-volume' })).points);
  const selected = await api.dashboard('alice', { currency: 'GBP', supplier: 'bright paper', to: '2026-01-31' });
  assert.equal(selected.verified, 0);
  assert.deepEqual(selected.currencies, result.currencies);
  assert.equal(selected.prices[0].unitPrice, '0.055');
  assert.deepEqual(selected.prices[0].sources, [{ id: 'a', revision: 3, rowId: 1 }]);
  assert.equal((await api.dashboard('alice', { from: '2026-02-01' })).prices.length, 0);
  assert.deepEqual((await api.dashboard('bob', {})).suppliers, []);
});

test('identical price observations retain distinct invoice revisions and row IDs after filtering', async () => {
  const records = ['a', 'b', 'c'].map(id => invoice(id, '2026-02-20', '12'));
  for (const record of records) record.lineItems = [5, 2].map(id => ({ id, fields: [
    field('line_item_description', 'Paper'), field('line_item_units_of_measure', 'box'),
    field('line_item_unit_price_gross', '6'),
  ] }));
  records[1].revision = 9;
  records[2].snapshot.status = 'corrected';
  const api = engine(records);
  const result = await api.dashboard('alice', { currency: 'USD', from: '2026-02-20', to: '2026-02-20' });
  assert.deepEqual(result.prices.map(p => p.sources), [
    [{ id: 'a', revision: 3, rowId: 2 }], [{ id: 'a', revision: 3, rowId: 5 }],
    [{ id: 'b', revision: 9, rowId: 2 }], [{ id: 'b', revision: 9, rowId: 5 }],
  ]);
  assert.deepEqual(result.monthly[0].sources, [{ id: 'a', revision: 3 }, { id: 'b', revision: 9 }]);
  assert.deepEqual((await api.dashboard('bob', {})).prices, []);
});

test('supplier spending agrees with the full register, across pages, corrections, credits and currencies', async () => {
  const records = Array.from({ length: 7 }, (_, id) => invoice(String(id), '2026-01-31', '0.10'));
  records.push(invoice('credit', '2026-02-01', '-0.15', 'USD', 'BRIGHT   paper'),
    invoice('foreign', '2026-01-31', '9007199254740993.000001', 'EUR'));
  records[0].snapshot.values.amount_total_gross = '0.20';
  const api = engine(records);
  const result = await api.report('alice', { metric: 'supplier-spend' });
  const register = verifiedSummary(records, { page: 2, pageSize: 5 });
  assert.equal(result.contributingInvoices, 9);
  assert.deepEqual(result.points.map(({ supplier, total, currency, sources }) =>
    ({ supplier, total, currency, count: sources.length })), register.groups);
  assert.deepEqual(result.points.map(p => p.total), ['9007199254740993.000001', '0.65']);
  assert.deepEqual(result.points[1].sources.map(r => r.id), ['0', '1', '2', '3', '4', '5', '6', 'credit']);
  assert.equal(JSON.stringify(result).includes('private.pdf'), false);
  assert.deepEqual((await api.report('bob', { metric: 'supplier-spend' })).points, []);
});

test('monthly spending uses inclusive issue dates, explicit scopes and distinct invoice revisions', async () => {
  const records = [
    invoice('a', '2025-12-31', '5'), invoice('b', '2026-01-01', '0'),
    invoice('c', '2026-01-02', '15'), invoice('d', '2026-01-01', '10', 'EUR'),
    invoice('e', '2026-01-01', '20', 'USD', 'Paper Works'),
  ];
  const api = engine(records);
  const query = { metric: 'monthly-spend', from: '2025-12-31', to: '2026-01-01', currency: 'USD', supplier: 'bright paper' };
  assert.deepEqual((await api.report('alice', query)).points, [
    { month: '2025-12', total: '5.00', currency: 'USD', sources: [{ id: 'a', revision: 3 }] },
    { month: '2026-01', total: '0.00', currency: 'USD', sources: [{ id: 'b', revision: 3 }] },
  ]);
  records[1].snapshot.status = 'corrected';
  assert.equal((await api.report('alice', query)).points.length, 1);
  records[1].snapshot = { ...records[1].snapshot, status: 'verified', values: { amount_total_gross: '12' } };
  records[1].revision = 5;
  const latest = (await api.report('alice', query)).points[1];
  assert.equal(latest.total, '12.00');
  assert.deepEqual(latest.sources, [{ id: 'b', revision: 5 }]);
});

test('volume counts dated verified invoices once, even when monetary aggregation is unsafe', async () => {
  const records = [invoice('a', '2026-02-14', '15'), invoice('b', '14/02/2026', '', '', ''),
    invoice('c', '01/02/2026', '50'), invoice('d', '2026-02-22', '10')];
  records[3].snapshot.currencyUnresolved = true;
  const api = engine(records);
  const spending = await api.report('alice', { metric: 'monthly-spend' });
  assert.equal(spending.points[0].total, '15.00');
  assert.equal(spending.excluded.length, 3);
  const volume = await api.report('alice', { metric: 'invoice-volume' });
  assert.equal(volume.points[0].count, 3);
  assert.deepEqual(volume.points[0].sources.map(r => r.id), ['a', 'b', 'd']);
  assert.deepEqual(volume.excluded, [{ id: 'c', revision: 3, issues: ['Issue date'] }]);
});

test('product prices preserve dates, row IDs, explicit units, corrected prices and row currency', async () => {
  const record = invoice('a', '2026-02-15', '', 'USD');
  const line = (id, unit, price) => ({ id, fields: [
    field('line_item_description', 'A4 paper'), field('line_item_units_of_measure', unit),
    { ...field('line_item_unit_price_gross', price), id: 'price' + id }, field('line_item_currency', 'EUR'),
  ] });
  record.lineItems = [line(7, 'pack', '6.70'), line(2, 'sheet', '0.054'), line(8, '', '1.00'), line(9, 'box', '')];
  record.snapshot.values.price7 = '6.25';
  const earlier = invoice('b', '2026-01-02', '80');
  earlier.lineItems = [line(4, '', '5.75')];
  earlier.snapshot.customFields = [{ id: 'unit', scope: 'line_item', printedLabel: 'Unit of measure' }];
  earlier.snapshot.values['custom-unit-row-4'] = 'pack';
  const api = engine([record, earlier]);
  const result = await api.report('alice', { metric: 'product-prices' });
  assert.equal(result.contributingInvoices, 2);
  assert.deepEqual(result.points.map(p => [p.issuedOn, p.unit, p.unitPrice, p.sources[0].rowId]), [
    ['2026-01-02', 'pack', '5.75', 4], ['2026-02-15', 'sheet', '0.054', 2], ['2026-02-15', 'pack', '6.25', 7],
  ]);
  assert.deepEqual(result.excluded.map(r => r.issues), [['Unit'], ['Gross unit price']]);
  const filtered = await api.report('alice', { metric: 'product-prices', product: 'A4 paper', unit: 'pack', currency: 'EUR' });
  assert.equal(filtered.points.length, 2);
  assert.deepEqual(filtered.points[1].sources, [{ id: 'a', revision: 3, rowId: 7 }]);
  assert.deepEqual((await api.report('alice', { metric: 'product-prices', currency: 'USD' })).points, []);
  earlier.lineItems[0].fields.push(field('line_item_units_of_measure', 'sheet'));
  assert.equal((await api.report('alice', { metric: 'product-prices', unit: 'pack' })).points.length, 1);
});
