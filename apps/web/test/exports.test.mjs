import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'vite';

const vite = await createServer({
  configFile: false, server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  optimizeDeps: { noDiscovery: true },
});
after(() => vite.close());
const path = '/src/features/analytics/exports/';
const { csv, reportRows, createFile } = await vite.ssrLoadModule(path + 'files.ts');
const { dataSheet, reportSheet } = await vite.ssrLoadModule(path + 'excel.ts');
const { analyticsReport, marketReport } = await vite.ssrLoadModule(path + 'report.ts');
const summary = { name: 'Review, "January"', savedAt: '2026-02-01', id: 'test' };

test('CSV quotes text and prevents formulas while retaining signed amounts', () => {
  const report = { ...summary, title: 'Analytics', sections: [{ title: 'Purchases', rows: [
    ['=A1', '-12.50', 'USD', '  @example'], ['line 1\nline 2', 'a "quoted" note'],
  ] }] };
  const data = csv(report);
  assert.ok(data.startsWith('\uFEFF'));
  assert.ok(data.includes('"Review, ""January"""'));
  assert.ok(data.includes('"\'=A1","-12.50","USD","\'  @example"'));
  assert.ok(data.includes('"line 1\nline 2","a ""quoted"" note"'));
});

test('Excel exports numbers, exact high-precision decimals and literal reviewer input', async () => {
  const report = { ...summary, title: 'Market', sections: [{ title: 'Price', rows: [
    ['Price', '972.9331822', 'LKR'], ['Difference', '0.1234567890123456789', 'USD'], ['Evidence', '=2+2'],
  ] }] };
  const sheet = dataSheet(reportRows(report));
  assert.equal(sheet.stickyRowsCount, 1);
  assert.deepEqual(sheet.autoFilter.to, { row: sheet.data.length, column: 5 });
  const [price, diff, evidence] = sheet.data.slice(-3).map(row => row[2]);
  assert.equal(price.value, 972.9331822);
  assert.equal(diff.value, '0.1234567890123456789');
  assert.equal(evidence.type, String);
  assert.equal(evidence.formula, undefined);
  const values = reportSheet(report).data;
  assert.equal(values.find(row => row[0].value === 'Price' && row[1])[1].value, price.value);
  assert.equal(values.find(row => row[0].value === 'Difference')[1].value, diff.value);
  assert.equal(values.find(row => row[0].value === 'Evidence')[1].type, String);
  const book = await createFile(report, 'xlsx');
  assert.deepEqual([...new Uint8Array(await book.slice(0, 2).arrayBuffer())], [80, 75]);
});

test('Excel report groups fields and keeps long notes, missing months and the selected month readable', () => {
  const report = { ...summary, title: 'Market insights', sections: [
    { title: 'Verified purchase', rows: [['Description', 'Notebooks'], ['Source', 'Long source '.repeat(20)]] },
    { title: 'Price history', bars: true, rows: [['2026-01', '3142.0000000000', 'USD / tonne', 'Selected chart month'],
      ['2026-02', 'Missing', 'USD / tonne'], ['2026-03', '1571', 'USD / tonne']] },
  ] };
  const sheet = reportSheet(report);
  assert.equal(sheet.sheet, 'Report');
  assert.equal(sheet.showGridLines, false);
  const rows = sheet.data;
  assert.equal(rows[1][0].value, report.name);
  assert.equal(rows[3][0].columnSpan, 4);
  assert.equal(rows[5][1].columnSpan, 3);
  assert.ok(rows[5][1].height > rows[4][1].height);
  const index = rows.findIndex(row => row[0].value.includes('Selected'));
  assert.equal(sheet.conditionalFormatting[0].cellRange.from.row, index + 1);
  assert.equal(rows[index][1].value, 3142);
  assert.equal(rows[index][3].value, 1);
  assert.equal(rows[index + 1][1].value, 'Missing');
  assert.equal(rows[index + 1][3].value, '');
  assert.equal(rows[index + 2][3].value, 0.5);
});

test('analytics downloads use only saved panels in the original order and keep currencies separate', () => {
  const report = analyticsReport({ ...summary, snapshot: { layout: ['InvoiceVolume', 'MonthlySpend'],
    filters: {}, table: true, data: { verified: 2, volume: [{ month: '2026-01', count: 2 }],
      totals: [{ currency: 'USD', total: '10' }, { currency: 'LKR', total: '1000' }],
      monthly: [{ label: '2026-01', currency: 'USD', total: '10', count: 1 },
        { label: '2026-01', currency: 'LKR', total: '1000', count: 1 }],
      excluded: { spending: { count: 0, reasons: {} } },
    } } });
  assert.deepEqual(report.sections.map(s => s.title), ['Overview', 'Invoice volume', 'Monthly spending', 'Exclusions']);
  assert.deepEqual(report.sections[2].rows.map(row => row[2]), ['USD', 'LKR']);
});

test('market downloads retain source row zero, evidence, gaps and the selected chart month', () => {
  const report = marketReport({ ...summary, snapshot: {
    result: { item: { source: { id: 'abc', revision: 3, rowId: 0 }, filename: 'demo.pdf' },
      status: 'unavailable', missingFields: ['unit'], mapping: {
        confirmation: { purityPercent: 99.7, evidence: 'Certificate' }, confirmedAt: '2026-01-01',
      } },
    trend: [{ month: '2026-01', value: null }], selected: '2026-01',
  } });
  const data = csv(report);
  for (const value of ['Row ID 0', 'Certificate', 'Missing', 'Selected chart month']) assert.ok(data.includes(value));
});
