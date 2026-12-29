import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'vite';

const vite = await createServer({
  configFile: false,
  server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  optimizeDeps: { noDiscovery: true },
});
after(() => vite.close());
const market = await vite.ssrLoadModule('/src/features/analytics/market/market.ts');
const { saveReport } = await vite.ssrLoadModule('/src/features/analytics/market/reports.ts');
const ref = { id: 'demo', revision: 4, rowId: 0 };
const signal = new AbortController().signal;

test('save pins the revision, releases and chart window without submitting prices or reviewer data', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => Response.json({}));
  const chart = { end: '2026-02', selected: '2025-12', data: [{ value: 99 }] };
  await saveReport('Private', { ...ref, unitPrice: 999 }, 'version', 'a', 'b', chart);
  await saveReport('History', ref, 'version', '', '', chart);
  const [[url, first], [, second]] = fetch.mock.calls.map(c => c.arguments);
  assert.equal(url, '/api/market/reports');
  assert.equal(first.method, 'POST');
  assert.deepEqual(JSON.parse(first.body), { name: 'Private', ...ref, version: 'version', commodity: 'a',
    fx: 'b', end: '2026-02', selected: '2025-12' });
  assert.deepEqual(JSON.parse(second.body), { name: 'History', ...ref, version: 'version' });
});

test('the request pins the actual row and revision and uses only explicit releases', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => Response.json({}));
  await market.getComparison(ref, '', '', signal);
  await market.getComparison(ref, 'aluminium', '', signal);
  await market.getComparison(ref, 'aluminium', 'rate', signal);
  const path = '/api/market/comparisons/demo/4/0';
  assert.deepEqual(fetch.mock.calls.map(call => call.arguments[0]), [
    path, path + '?commodity=aluminium', path + '?commodity=aluminium&fx=rate',
  ]);
  for (const call of fetch.mock.calls) assert.equal(call.arguments[1].signal, signal);
});

test('review decisions send evidence without purchase amounts, and revocation accepts an empty response', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => new Response(null, { status: 204 }));
  const confirmation = { product: 'primary-unalloyed-aluminium-ingot', purityPercent: 99.7,
    marketComparable: true, priceBasisComparable: true, evidence: 'Fictional certificate and terms.' };
  await market.saveDecision(ref, confirmation);
  await market.saveDecision(ref, null);
  const [[putPath, put], [deletePath, remove]] = fetch.mock.calls.map(call => call.arguments);
  assert.equal(putPath, '/api/market/mappings/demo/4/0');
  assert.equal(deletePath, putPath);
  assert.equal(put.method, 'PUT');
  assert.deepEqual(JSON.parse(put.body), confirmation);
  assert.equal(remove.method, 'DELETE');
  assert.equal(remove.body, undefined);
});

test('the monthly window respects release boundaries and leaves gaps unfilled', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => Response.json({ value: '3000.1234567890' }));
  const release = { snapshot: 'chosen', coverage: { first: '2025-11', last: '2026-01', missing: ['2025-12'] } };
  const trend = await market.getTrend(release, '2026-01', signal);
  assert.deepEqual(trend.map(item => item.month), ['2025-11', '2025-12', '2026-01']);
  assert.equal(trend[1].value, null);
  assert.deepEqual(fetch.mock.calls.map(call => call.arguments[0]), [
    '/api/market/snapshots/chosen/2025-11', '/api/market/snapshots/chosen/2026-01',
  ]);
  assert.equal(market.observationLabel(trend[0].value, 'USD'), 'USD 3,000.123456789');
  assert.equal(market.observationLabel('0.0000000001', 'LKR'), 'LKR 0.0000000001');
  assert.equal(market.observationLabel(null, 'USD'), '—');
  assert.equal(market.monthsThrough('2026-02', '1960-01').length, 6);
});

test('unimported sources never become selectable releases', async t => {
  t.mock.method(globalThis, 'fetch', async () => Response.json([{ snapshot: null }, { snapshot: 'available' }]));
  assert.deepEqual(await market.getReleases(signal), [{ snapshot: 'available' }]);
});
