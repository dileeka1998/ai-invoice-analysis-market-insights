require('reflect-metadata');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');
const { createApplication } = require('../dist/app.js');
const { InvoicesRepository } = require('../dist/invoices/repositories/invoices.repository.js');
const { ComparisonService } = require('../dist/market/comparison.service.js');
const { MappingRepository } = require('../dist/market/mapping.repository.js');
const { MarketData } = require('../dist/market/market-data.js');
const { comparePrice, massUnit } = require('../dist/market/price-comparison.js');

const ref = { id: randomUUID(), revision: 4, rowId: 0 };
const confirmation = {
  product: 'primary-unalloyed-aluminium-ingot', purityPercent: 99.7, evidence: 'Test certificate and delivery terms',
  marketComparable: true, priceBasisComparable: true,
};
const commodity = 'a'.repeat(64), fx = 'b'.repeat(64);
const field = (label, value) => ({ id: label, label, value, source: { pageIndex: 0 } });
function invoice({ id = ref.id, date = '2024-05-18', label = 'Primary aluminium ingots 99.7%', unit = 'kg',
  price = '30', currency = 'LKR', quantity = '2', supplier = 'Supplier', revision = 4 } = {}) {
  return {
    id, filename: 'fixture.pdf', revision, verifiedAt: new Date(),
    snapshot: { status: 'verified', values: {}, addedRows: 0 },
    headerFields: [field('date_issue', date), field('vendor_name', supplier), field('invoice_currency', currency)],
    lineItems: [{ id: 0, fields: [field('line_item_description', label), field('line_item_units_of_measure', unit),
      field('line_item_quantity', quantity), field('line_item_unit_price_gross', price)] }],
  };
}

function setup(records, app) {
  const decisions = new Map();
  const key = (owner, row) => JSON.stringify([owner, row.id, row.revision, row.rowId]);
  const repository = { verified: async owner => owner === 'alice' ? records : [] };
  const mappings = {
    find: async (owner, row) => decisions.get(key(owner, row)) ?? null,
    change: async (owner, row, decision) => {
      if (!decision) return decisions.delete(key(owner, row));
      const mapping = { confirmation: decision, confirmedAt: new Date() };
      decisions.set(key(owner, row), mapping);
      return mapping;
    },
  };
  const market = { observation: async (snapshot, month) => ({
    snapshot, month, frequency: 'monthly', sourceUrl: 'https://example.test',
    publisher: snapshot === commodity ? 'World Bank' : 'CBSL', releaseLabel: 'Fixture',
    coverage: { first: '2024-04', last: '2024-08', count: 4, missing: ['2024-07'] },
    ...(snapshot === commodity
      ? { series: 'wb-aluminium', currency: 'USD', unit: 'metric tonne', value: month === '2024-07' ? null : '2500.0000000000' }
      : { series: 'cbsl-lkr-per-usd', currency: 'LKR', unit: 'USD', value: month === '2024-05' ? '10.0000000000' : null }),
  }) };
  market.release = snapshot => market.observation(snapshot, '2024-05');
  if (app) {
    Object.assign(app.get(InvoicesRepository), repository);
    Object.assign(app.get(MappingRepository), mappings);
    Object.assign(app.get(MarketData), market);
  }
  return new ComparisonService(repository, mappings, market);
}

test('market arithmetic keeps exact mass and currency conversions and rounds only the percentage', () => {
  assert.deepEqual(comparePrice('30', massUnit('kilograms'), '2500', '10'), {
    referencePrice: '25.00', difference: '5.00', differencePercent: '20.00', unit: 'kg', currency: 'LKR', unitsPerTonne: 1000 });
  assert.equal(comparePrice('0.002', massUnit('g'), '2500').difference, '-0.0005');
  assert.equal(comparePrice('2.5', massUnit('kg'), '2500').differencePercent, '0.00');
  assert.equal(comparePrice('19999', massUnit('t'), '20000').differencePercent, '-0.01');
  assert.equal(comparePrice('9007199254740993.000001', massUnit('metric tonnes'), '1').difference, '9007199254740992.000001');
  assert.equal(comparePrice('3', massUnit('kg'), '1.0000000001', '1.0000000001').referencePrice, '0.00100000000020000000001');
  assert.equal(massUnit('ton'), null);
});

test('only a confirmed current verified row can use matching monthly releases', async () => {
  const records = [invoice()];
  const service = setup(records);
  const compare = releases => service.compare('alice', ref, releases);
  assert.equal((await compare({ commodity, fx })).reason, 'confirmation-required');
  await service.change('alice', ref, confirmation);
  assert.equal((await compare({})).reason, 'commodity-snapshot-required');
  assert.equal((await compare({ commodity })).reason, 'fx-snapshot-required');
  await assert.rejects(compare({ commodity: fx }), { status: 400 });
  await assert.rejects(compare({ commodity, fx: commodity }), { status: 400 });
  const result = await compare({ commodity, fx });
  assert.equal(result.status, 'matched');
  assert.equal(result.comparison.referencePrice, '25.00');
  assert.equal(result.commodity.month, '2024-05');
  assert.equal(result.fx.month, result.commodity.month);
  assert.deepEqual(result.item.source, ref);
  records[0] = invoice({ date: '2024-06-01' });
  const missing = await compare({ commodity, fx });
  assert.equal(missing.reason, 'fx-month-missing');
  assert.equal(missing.fx.snapshot, fx);
  assert.equal(missing.fx.value, null);
  assert.equal(missing.comparison, null);
  records[0] = invoice({ date: '2024-07-01' });
  assert.equal((await compare({ commodity, fx })).reason, 'commodity-month-missing');
  records[0] = invoice({ price: 'USD 1.25' });
  assert.equal((await compare({ commodity })).comparison.differencePercent, '-50.00');
  await assert.rejects(compare({ commodity, fx }), { status: 400 });
  records[0].snapshot.status = 'corrected';
  await assert.rejects(compare({ commodity }), { status: 404 });
  records[0] = invoice({ revision: 6 });
  await assert.rejects(compare({ commodity }), { status: 409 });
  assert.equal((await service.compare('alice', { ...ref, revision: 6 }, { commodity })).reason, 'confirmation-required');
});

test('incompatible goods, grades, units, currencies and credits cannot be mapped', async () => {
  for (const options of [{ label: 'Aluminium window frame' }, { label: 'Scrap aluminum ingots' },
    { label: 'Aluminium ingot 95%' }, { label: 'Aluminium ingot 99.9%' }, { price: '0' },
    { price: '-1' }, { date: '2004-11-01' }, { unit: 'box' }, { currency: 'EUR' }, { quantity: '-4' }]) {
    const service = setup([invoice(options)]);
    await assert.rejects(service.change('alice', ref, confirmation), { status: 400 }, JSON.stringify(options));
  }
  const record = invoice();
  record.snapshot.currencyUnresolved = true;
  const unavailable = await setup([record]).compare('alice', ref, {});
  assert.equal(unavailable.reason, 'incomplete-purchase');
  assert.deepEqual(unavailable.missingFields, ['currency']);
  const incomplete = invoice({ unit: '', date: '03/04/2024' });
  assert.deepEqual((await setup([incomplete]).compare('alice', ref, {})).missingFields, ['issuedOn', 'unit']);
});

test('internal history preserves sources and excludes unlike, later, same-day and unverified purchases', async () => {
  const target = invoice({ label: 'A4 paper', unit: 'ream' });
  const earlier = options => invoice({ id: randomUUID(), label: 'A4 paper', unit: 'ream', date: '2024-02-10', ...options });
  const prior = earlier({ supplier: 'Other vendor' });
  const reopened = earlier({});
  reopened.snapshot.status = 'corrected';
  const records = [target, prior, reopened, earlier({ label: 'A3 paper' }), earlier({ unit: 'box' }),
    earlier({ date: '2024-05-18' }), earlier({ date: '2025-01-01' }), earlier({ currency: 'USD' }), earlier({ price: '0' })];
  const report = await setup(records).compare('alice', ref, {});
  assert.equal(report.status, 'internal-history');
  assert.equal(report.comparison, null);
  assert.deepEqual(report.history.map(p => p.source), [{ ...ref, id: prior.id }]);
  assert.equal((await setup([target]).compare('alice', ref, {})).status, 'unavailable');
});

test('market HTTP routes enforce ownership, origin, explicit confirmation, revision checks and revocation', async t => {
  const origin = 'http://127.0.0.1:5173';
  const app = await createApplication({ host: '127.0.0.1', port: 0, publicOrigin: origin,
    sessionSecret: randomUUID(), demo: true }, true);
  t.after(() => app.close());
  const records = [invoice()];
  setup(records, app);
  await app.listen(0, '127.0.0.1');
  const base = await app.getUrl() + '/api/';
  const request = (path, cookie, method = 'GET', body, source = origin) => fetch(base + path, {
    method, headers: { Origin: source, Cookie: cookie, 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  async function login(name) {
    const res = await request('session', '', 'POST', { email: name.toLowerCase() + '@example.test',
      password: 'Invoice-' + name + '-2026!' });
    return res.headers.get('set-cookie').split(';')[0];
  }
  const alice = await login('Alice'), bob = await login('Bob');
  const row = ref.id + '/4/0';
  const map = 'market/mappings/' + row;
  const read = 'market/comparisons/' + row + '?commodity=' + commodity + '&fx=' + fx;
  assert.equal((await request(read, '')).status, 401);
  assert.equal((await request(map, bob, 'PUT', confirmation)).status, 404);
  assert.equal((await request(map, alice, 'PUT', confirmation, 'http://localhost:1111')).status, 403);
  for (const invalid of [{ owner: 'alice' }, { purityPercent: 92 }, { purityPercent: '99.7' },
    { marketComparable: false }, { priceBasisComparable: 'true' }, { evidence: ' ' }, { product: 'aluminium' }]) {
    assert.equal((await request(map, alice, 'PUT', { ...confirmation, ...invalid })).status, 400);
  }
  assert.equal((await request(map, alice, 'PUT', confirmation)).status, 200);
  assert.equal((await request(read, bob)).status, 404);
  assert.equal((await request(read + '&unitPrice=1', alice)).status, 400);
  assert.equal((await request(read.replace('/4/0', '/3/0'), alice)).status, 409);
  assert.equal((await request(read.replace('/4/0', '/4/1'), alice)).status, 404);
  const response = await request(read, alice);
  assert.equal(response.headers.get('cache-control'), 'no-store');
  const result = await response.json();
  assert.equal(result.status, 'matched');
  const reports = 'market/reports';
  const save = { ...ref, commodity, fx, name: '  Ingot <script>review</script>  ', version: result.version,
    end: '2024-08', selected: '2024-07' };
  assert.equal((await request(reports, '')).status, 401);
  assert.equal((await request(reports, bob, 'POST', save)).status, 404);
  assert.equal((await request(reports, alice, 'POST', save, 'http://localhost:1111')).status, 403);
  for (const bad of [{ name: ' ' }, { name: 'x'.repeat(101) }, { owner: 'bob' }, { comparison: {} },
    { rowId: -1 }, { end: '2024-13' }, { selected: '2024-03' }, { version: 'invalid' }]) {
    assert.equal((await request(reports, alice, 'POST', { ...save, ...bad })).status, 400);
  }
  assert.equal((await request(reports, alice, 'POST', { ...save, version: '0'.repeat(64) })).status, 409);
  const savedResponse = await request(reports, alice, 'POST', save);
  assert.equal(savedResponse.status, 201);
  const report = await savedResponse.json();
  assert.equal(report.name, save.name.trim());
  assert.equal(report.snapshot.selected, '2024-07');
  assert.equal(report.snapshot.trend.length, 5);
  assert.equal(report.snapshot.trend[3].value, null);
  assert.deepEqual(report.snapshot.result, result);
  const url = reports + '/' + report.id;
  assert.deepEqual(await (await request(reports, bob)).json(), []);
  assert.deepEqual(await (await request('analytics/workspaces', alice)).json(), []);
  assert.equal((await request(url, bob)).status, 404);
  assert.equal((await request(url + '/report', bob)).status, 404);
  assert.equal((await request(url, bob, 'DELETE')).status, 404);
  assert.equal((await request(url, alice, 'DELETE', undefined, 'http://localhost:1111')).status, 403);
  assert.equal((await request(map, bob, 'DELETE')).status, 404);
  assert.equal((await request(map, alice, 'DELETE')).status, 204);
  assert.equal((await (await request(read, alice)).json()).reason, 'confirmation-required');
  assert.equal((await request(reports, alice, 'POST', save)).status, 409);
  assert.deepEqual(await (await request(url, alice)).json(), report);
  const file = await request(url + '/report', alice);
  assert.match(file.headers.get('content-disposition'), /attachment.*market-report-/);
  assert.equal(file.headers.get('cache-control'), 'no-store');
  const html = await file.text();
  assert.doesNotMatch(html, /<script>/);
  for (const value of ['&lt;script&gt;', '20.00%', '25.00', confirmation.evidence, commodity, fx, 'Missing']) {
    assert.ok(html.includes(value), value);
  }
  assert.equal((await request(url, alice, 'DELETE')).status, 204);
  assert.equal((await request(url, alice)).status, 404);

  records[0] = invoice({ label: 'Paper', unit: 'ream' });
  records.push(invoice({ id: randomUUID(), label: 'Paper', unit: 'ream', date: '2024-01-01', supplier: 'Former supplier' }));
  const history = await (await request('market/comparisons/' + row, alice)).json();
  const previous = { ...ref, name: 'Paper', version: history.version };
  const copy = await (await request(reports, alice, 'POST', previous)).json();
  assert.equal(copy.snapshot.result.status, 'internal-history');
  records.pop();
  assert.equal((await request(reports, alice, 'POST', previous)).status, 409);
  const archived = await request(reports + '/' + copy.id + '/report', alice);
  assert.match(await archived.text(), /Former supplier/);
});
