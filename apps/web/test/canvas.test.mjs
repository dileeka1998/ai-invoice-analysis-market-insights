import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createServer } from 'vite';

// Load the same TSX library as the browser without starting an HTTP listener.
process.env.OPENUI_TELEMETRY_DISABLED = '1';
const vite = await createServer({
  configFile: false,
  server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  esbuild: { jsx: 'automatic' },
  optimizeDeps: { noDiscovery: true },
});
after(() => vite.close());

const path = '/src/features/analytics/canvas/';
const { default: OpenUICanvas } = await vite.ssrLoadModule(path + 'OpenUICanvas.tsx');
const { canvasProgram, defaultLayout, marketLayout, togglePanel, movePanel } = await vite.ssrLoadModule(path + 'layout.ts');
const { snapshotSeries } = await vite.ssrLoadModule('/src/features/analytics/api/workspaces.ts');

test('a hidden price panel keeps a valid selection and drops one excluded by new filters', () => {
  const prices = [{ product: 'Paper', supplier: 'North', unit: 'pack', currency: 'USD' }];
  const selected = JSON.stringify(['Paper', 'North', 'pack', 'USD']);
  const missing = JSON.stringify(['Paper', 'North', 'pack', 'EUR']);
  assert.equal(snapshotSeries(['InvoiceVolume'], selected, prices), selected);
  assert.equal(snapshotSeries(['InvoiceVolume'], missing, prices), '');
  assert.equal(snapshotSeries(defaultLayout, missing, prices), missing);
  assert.equal(snapshotSeries(defaultLayout, selected, []), '');
});

function* layouts(remaining, order = []) {
  if (order.length) yield order;
  for (const panel of remaining) {
    yield* layouts(remaining.filter(item => item !== panel), [...order, panel]);
  }
}

test('OpenUI renders all 64 report selections in order without embedding invoice data in the program', () => {
  const panels = Object.fromEntries(defaultLayout.map(panel =>
    [panel, createElement('section', null, 'Example supplier / ' + panel)]));
  let checked = 0;
  for (const layout of layouts(defaultLayout)) {
    const html = renderToStaticMarkup(createElement(OpenUICanvas, { layout, panels }));
    assert.match(html, /data-renderer="openui"/);
    const values = Array.from(html.matchAll(/<section>(.*?)<\/section>/g), match => match[1]);
    assert.deepEqual(values, layout.map(panel => 'Example supplier / ' + panel));
    assert.doesNotMatch(canvasProgram(layout), /Example supplier/);
    checked++;
  }
  assert.equal(checked, 64);
});

test('only registered, distinct reports can enter a nonempty OpenUI program', () => {
  for (const layout of [[], ['UnitPrices', 'UnitPrices'], ['Unknown'], ['MonthlySpend(), Query'], ['constructor']]) {
    assert.throws(() => canvasProgram(layout), /Invalid report layout/);
  }
});

test('the live market canvas stays separate from saved dashboard layouts and keeps data out of OpenUI', () => {
  const panels = Object.fromEntries(marketLayout.map(name =>
    [name, createElement('section', null, 'Private row / ' + name)]));
  const html = renderToStaticMarkup(createElement(OpenUICanvas, { layout: marketLayout, panels }));
  assert.match(html, /data-renderer="openui"/);
  assert.deepEqual(Array.from(html.matchAll(/<section>(.*?)<\/section>/g), match => match[1]),
    ['Private row / MarketComparison', 'Private row / MarketReference', 'Private row / MarketHistory']);
  assert.doesNotMatch(canvasProgram(marketLayout), /Private row/);
  assert.throws(() => canvasProgram(['MarketComparison', 'UnitPrices']), /Invalid report layout/);
  assert.throws(() => canvasProgram(['MarketHistory']), /Invalid report layout/);
});

test('removing a report preserves order, restoring it appends it, and one report stays visible', () => {
  const initial = Object.freeze(['UnitPrices', 'InvoiceVolume']);
  const one = togglePanel(initial, 'UnitPrices');
  assert.deepEqual(one, ['InvoiceVolume']);
  assert.equal(togglePanel(one, 'InvoiceVolume'), one);
  assert.deepEqual(togglePanel(one, 'UnitPrices'), ['InvoiceVolume', 'UnitPrices']);
});

test('moves affect only adjacent visible reports and stop at either end', () => {
  const initial = Object.freeze(['InvoiceVolume', 'MonthlySpend', 'UnitPrices']);
  assert.equal(movePanel(initial, 'InvoiceVolume', -1), initial);
  assert.equal(movePanel(initial, 'UnitPrices', 1), initial);
  assert.equal(movePanel(initial, 'SupplierSpend', 1), initial);
  const next = movePanel(initial, 'MonthlySpend', 1);
  assert.deepEqual(next, ['InvoiceVolume', 'UnitPrices', 'MonthlySpend']);
  assert.deepEqual(movePanel(next, 'MonthlySpend', -1), initial);
});
