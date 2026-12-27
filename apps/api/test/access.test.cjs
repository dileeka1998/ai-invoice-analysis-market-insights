require('reflect-metadata');
const { randomBytes } = require('node:crypto');
const assert = require('node:assert/strict');
const { after, before, test } = require('node:test');
const { createApplication } = require('../dist/app.js');

const workspace = process.env.APP01_TEST_URL && new URL(process.env.APP01_TEST_URL);
if (workspace && (workspace.protocol !== 'http:' || workspace.hostname !== '127.0.0.1')) {
  throw new Error('Run the fictional HTTP checks against a local APP-01 workspace.');
}
const origin = workspace ? workspace.origin : 'http://127.0.0.1:5173';
let app, base;

before(async () => {
  if (workspace) {
    base = workspace.origin;
    return;
  }
  app = await createApplication({
    host: '127.0.0.1', port: 0, publicOrigin: origin,
    sessionSecret: randomBytes(32).toString('hex'), demo: true,
  }, true);
  await app.listen(0, '127.0.0.1');
  base = await app.getUrl();
});

after(async () => { if (app) await app.close(); });

function post(path, body, cookie, source = origin) {
  return fetch(`${base}/api/${path}`, {
    method: 'POST',
    headers: {
      Origin: source,
      ...(cookie ? { Cookie: cookie } : {}),
      ...(body ? { 'Content-Type': 'application/json' } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
}

function get(path, cookie) {
  return fetch(`${base}/api/${path}`, { headers: cookie ? { Cookie: cookie } : {} });
}

async function signIn(email, password) {
  const result = await post('session', { email, password });
  assert.equal(result.status, 200);
  const cookie = result.headers.get('set-cookie');
  assert.match(cookie, /HttpOnly/);
  assert.match(cookie, /SameSite=Strict/);
  assert.match(cookie, /Path=\/api/);
  assert.equal('passwordHash' in await result.json(), false);
  return cookie.split(';')[0];
}

test('market data requires a session, pins one release and offers no web import', async () => {
  const path = 'market/snapshots/' + '0'.repeat(64);
  assert.equal((await get('market/series')).status, 401);
  assert.equal((await get(path + '/2025-01')).status, 401);
  const alice = await signIn('alice@example.test', 'Invoice-Alice-2026!');
  assert.equal((await post('market/series', {}, alice)).status, 404);
  assert.equal((await get(path + '/2025-13', alice)).status, 400);
  assert.equal((await get('market/snapshots/latest/2025-01', alice)).status, 400);
  assert.equal((await get(path + '/2025-01', alice)).status, 404);
  const response = await get('market/series', alice);
  assert.equal(response.status, 200);
  assert.equal(response.headers.get('cache-control'), 'no-store');
  const records = await response.json();
  if (!workspace) return assert.deepEqual(records, []);
  assert.deepEqual(new Set(records.map(r => r.series)), new Set(['wb-aluminium', 'cbsl-lkr-per-usd']));
  for (const row of records.filter(r => r.snapshot)) {
    assert.ok(row.sourceUrl.startsWith('https://') && row.publisher && row.unit && row.currency);
    const endpoint = 'market/snapshots/' + row.snapshot + '/';
    const point = await (await get(endpoint + row.coverage.first, alice)).json();
    assert.equal(point.available, true);
    assert.equal(point.snapshot, row.snapshot);
    assert.equal(point.month, row.coverage.first);
    assert.match(point.value, /^\d+\.\d{10}$/);
    const unavailable = await (await get(endpoint + (row.coverage.missing[0] ?? '2099-12'), alice)).json();
    assert.equal(unavailable.available, false);
    assert.equal(unavailable.value, null);
  }
});

test('market comparisons reference verified rows and never select a release implicitly', async () => {
  const alice = await signIn('alice@example.test', 'Invoice-Alice-2026!');
  const bob = await signIn('bob@example.test', 'Invoice-Bob-2026!');
  const path = 'market/comparisons/';
  const missing = path + '11000000-0000-4000-8000-000000000001/1/0';
  assert.equal((await get(missing)).status, 401);
  assert.equal((await get(missing, alice)).status, 404);
  const register = await (await get('invoices/verified?pageSize=5', alice)).json();
  for (const { id, revision } of register.items) {
    const invoice = await (await get('invoices/verified/' + id, alice)).json();
    for (const row of invoice.lineItems.slice(0, 5)) {
      const url = path + [id, revision, row.id].join('/');
      const response = await get(url, alice);
      assert.equal(response.status, 200);
      const result = await response.json();
      assert.deepEqual(result.item.source, { id, revision, rowId: row.id });
      assert.equal(result.item.unitPrice, row.unitPrice);
      assert.equal(result.comparison, null);
      assert.ok(result.reason);
      assert.equal((await get(url, bob)).status, 404);
    }
  }
});

test('authentication is required for listing and direct invoice requests', async () => {
  assert.equal((await get('invoices')).status, 401);
  assert.equal((await get('invoices/verified')).status, 401);
  assert.equal((await get('invoices/inv-1001')).status, 401);
  assert.equal((await post('session', { email: 'alice@example.test', password: 'wrong' })).status, 401);
  assert.equal((await post('session', { email: 'missing@example.test', password: 'wrong' })).status, 401);
});

test('sign-in validates DTO fields and preserves normalized email lookup', async () => {
  for (const [body, message] of [
    [{ email: 'not-an-email', password: 'Invoice-Alice-2026!' }, 'Enter a valid email address.'],
    [{ email: 'alice@example.test', password: 123 }, 'Enter your password.'],
    [{ email: 'alice@example.test' }, 'Enter your password.'],
    [{ email: 'alice@example.test', password: '' }, 'Enter your password.'],
    [{ email: 'alice@example.test', password: 'x'.repeat(257) }, 'Password must be at most 256 characters.'],
  ]) {
    const response = await post('session', body);
    assert.equal(response.status, 400);
    assert.equal(response.headers.get('set-cookie'), null);
    assert.ok((await response.json()).message.includes(message));
  }

  const response = await post('session', {
    email: '  ALICE@EXAMPLE.TEST  ', password: 'Invoice-Alice-2026!', userId: 'bob',
  });
  assert.equal(response.status, 200);
  assert.equal((await response.json()).email, 'alice@example.test');
});

test('the server scopes invoice lists and detail requests to the signed-in owner', async () => {
  const alice = await signIn('alice@example.test', 'Invoice-Alice-2026!');
  const bob = await signIn('bob@example.test', 'Invoice-Bob-2026!');
  const aliceList = await (await get('invoices?ownerId=bob', alice)).json();
  const bobList = await (await get('invoices', bob)).json();
  assert.deepEqual(aliceList.map(row => row.id), ['inv-1001', 'inv-1002']);
  assert.deepEqual(bobList.map(row => row.id), ['inv-2001']);
  assert.equal('ownerId' in aliceList[0], false);
  assert.equal((await get('invoices/inv-1001', alice)).status, 200);
  assert.equal((await get('invoices/inv-2001', bob)).status, 200);
  const foreign = await get('invoices/inv-2001', alice);
  const absent = await get('invoices/unknown', alice);
  assert.equal(foreign.status, 404);
  assert.deepEqual(await foreign.json(), await absent.json());
  assert.equal((await get('invoices/inv-1001', bob)).status, 404);
});

test('verified invoices exclude demo records and validate filters', { skip: Boolean(workspace) }, async () => {
  const cookie = await signIn('alice@example.test', 'Invoice-Alice-2026!');
  const list = await get('invoices/verified?ownerId=bob', cookie);
  assert.equal(list.status, 200);
  assert.equal((await list.json()).total, 0);
  for (const bad of ['page=0', 'pageSize=1000', 'from=2025-02-30', 'to=tomorrow', 'currency=$', 'eligibility=all']) {
    assert.equal((await get('invoices/verified?' + bad, cookie)).status, 400, bad);
  }
  assert.equal((await get('invoices/verified/11000000-0000-4000-8000-000000000001', cookie)).status, 404);
});

test('analytics requires a session and rejects unsupported commands and ambiguous filters', async () => {
  assert.equal((await get('analytics?metric=monthly-spend')).status, 401);
  assert.equal((await get('analytics/dashboard')).status, 401);
  const cookie = await signIn('alice@example.test', 'Invoice-Alice-2026!');
  for (const bad of ['ownerId=bob', 'metric=invoice-volume', 'currency=ZZZ', 'product=pens',
    'from=2026-02-29', 'supplier=a&supplier=b', 'from=2026-02-02&to=2026-01-01']) {
    assert.equal((await get('analytics/dashboard?' + bad, cookie)).status, 400, bad);
  }
  const dashboard = await get('analytics/dashboard?currency=USD', cookie);
  assert.equal(dashboard.status, 200);
  assert.equal(dashboard.headers.get('cache-control'), 'no-store');
  for (const bad of ['', 'metric=sql', 'metric=invoice-volume&metric=supplier-spend',
    'metric=monthly-spend&ownerId=bob', 'metric=monthly-spend&currency=ZZZ',
    'metric=supplier-spend&from=2026-02-29', 'metric=invoice-volume&from=2026-03-01&to=2026-02-28',
    'metric=monthly-spend&product=ink', 'metric=supplier-spend&supplier=%20',
    'metric=product-prices&unit=box&unit=each', 'metric=monthly-spend&page=2']) {
    assert.equal((await get('analytics?' + bad, cookie)).status, 400, bad);
  }
  for (const metric of ['supplier-spend', 'monthly-spend', 'invoice-volume', 'product-prices']) {
    const response = await get('analytics?metric=' + metric + '&currency=USD', cookie);
    assert.equal(response.status, 200);
    assert.equal(response.headers.get('cache-control'), 'no-store');
    if (!workspace) assert.deepEqual(await response.json(), {
      metric, filters: { currency: 'USD' }, points: [], contributingInvoices: 0, excluded: [],
    });
  }
});

test('analytics sources reconcile with the signed-in register, including rows outside the first page', async () => {
  const cookie = await signIn('alice@example.test', 'Invoice-Alice-2026!');
  const read = async path => {
    const response = await get(path, cookie);
    assert.equal(response.status, 200);
    return response.json();
  };
  const register = await read('invoices/verified?pageSize=5');
  const rows = [...register.items];
  for (let page = 2; rows.length < register.total; page++) {
    const next = await read('invoices/verified?pageSize=5&page=' + page);
    assert.equal(next.page, page);
    rows.push(...next.items);
  }
  const identity = row => row.id + ':' + row.revision;
  const eligible = rows.filter(row => !row.issues.length).map(identity).sort();
  const supplier = await read('analytics?metric=supplier-spend');
  const monthly = await read('analytics?metric=monthly-spend');
  const volume = await read('analytics?metric=invoice-volume');
  const prices = await read('analytics?metric=product-prices');
  const dashboard = await read('analytics/dashboard');
  assert.equal(dashboard.verified, rows.length);
  assert.equal(dashboard.excluded.spending.count, rows.length - eligible.length);
  assert.deepEqual(dashboard.prices, prices.points);
  assert.deepEqual(dashboard.volume, volume.points);
  assert.deepEqual(dashboard.totals.flatMap(point => point.sources.map(identity)).sort(), eligible);
  for (const [groups, report, label] of [[dashboard.monthly, monthly, 'month'], [dashboard.bySupplier, supplier, 'supplier']]) {
    assert.deepEqual(groups, report.points.map(point => ({
      label: point[label], total: point.total, currency: point.currency, count: point.sources.length, sources: point.sources,
    })));
  }
  const sources = response => response.points.flatMap(point => point.sources.map(identity)).sort();
  assert.deepEqual(sources(supplier), eligible);
  assert.deepEqual(sources(monthly), eligible);
  assert.deepEqual(sources(volume), rows.filter(row => row.issuedOn).map(identity).sort());
  const key = (label, currency) => JSON.stringify([label.toLowerCase(), currency]);
  const amounts = new Map(register.groups.map(g => [key(g.supplier, g.currency), g.total]));
  for (const point of supplier.points) assert.equal(point.total, amounts.get(key(point.supplier, point.currency)));
  const verified = new Set(rows.map(identity));
  for (const feed of [supplier, monthly, volume, prices]) {
    assert.equal(feed.contributingInvoices, new Set(sources(feed)).size);
    for (const item of feed.excluded) assert.ok(verified.has(identity(item)));
  }
  for (const point of prices.points) {
    assert.ok(verified.has(identity(point.sources[0])));
    assert.ok(Number.isInteger(point.sources[0].rowId));
  }
});

test('saved analytics are private, strictly validated, reproducible and removable', async () => {
  const path = 'analytics/workspaces';
  const alice = await signIn('alice@example.test', 'Invoice-Alice-2026!');
  const bob = await signIn('bob@example.test', 'Invoice-Bob-2026!');
  const data = await (await get('analytics/dashboard?currency=USD', alice)).json();
  const body = {
    name: '  Sales <script>alert(1)</script>  ', filters: { currency: 'USD' }, layout: ['InvoiceVolume', 'MonthlySpend'],
    table: true, series: '', version: data.version,
  };
  assert.equal((await get(path)).status, 401);
  assert.equal((await post(path, body, alice, 'http://127.0.0.1:5999')).status, 403);
  for (const invalid of [{ name: '  ' }, { layout: [] }, { layout: ['InvoiceVolume', 'InvoiceVolume'] },
    { layout: ['Unknown'] }, { filters: { ownerId: 'bob' } }, { filters: { to: '2026-02-30' } },
    { snapshot: data }, { series: 'unknown' }, { table: 'false' }, { ownerId: 'bob' }]) {
    assert.equal((await post(path, { ...body, ...invalid }, alice)).status, 400, JSON.stringify(invalid));
  }
  assert.equal((await post(path, { ...body, version: '0'.repeat(64) }, alice)).status, 409);
  const response = await post(path, body, alice);
  assert.equal(response.status, 201);
  const item = await response.json();
  const record = path + '/' + item.id;
  const remove = (cookie, source = origin) => fetch(base + '/api/' + record, {
    method: 'DELETE', headers: { Origin: source, Cookie: cookie },
  });
  try {
    assert.equal(item.name, body.name.trim());
    assert.deepEqual(item.snapshot.data, data);
    assert.deepEqual(await (await get(record, alice)).json(), item);
    const list = await (await get(path, alice)).json();
    assert.deepEqual(list.find(row => row.id === item.id), { id: item.id, name: item.name, savedAt: item.savedAt });
    assert.equal((await (await get(path, bob)).json()).some(row => row.id === item.id), false);
    assert.equal((await get(record, bob)).status, 404);
    assert.equal((await get(record + '/report', bob)).status, 404);
    assert.equal((await remove(bob)).status, 404);
    assert.equal((await remove(alice, 'http://127.0.0.1:5999')).status, 403);
    const report = await get(record + '/report', alice);
    assert.equal(report.status, 200);
    assert.equal(report.headers.get('cache-control'), 'no-store');
    assert.match(report.headers.get('content-disposition'), /attachment.*\.html/);
    const html = await report.text();
    assert.ok(html.includes(item.savedAt));
    assert.ok(!html.includes('<script>'));
    assert.match(html, /&lt;script&gt;/);
    assert.ok(html.indexOf('Invoice volume') < html.indexOf('Monthly spending'));
    assert.ok(!html.includes('Spending by supplier'));
  } finally {
    assert.equal((await remove(alice)).status, 204);
  }
  assert.equal((await get(record, alice)).status, 404);
});

test('sign-out revokes the session and foreign origins cannot change it', async () => {
  const cookie = await signIn('alice@example.test', 'Invoice-Alice-2026!');
  assert.equal((await post('session', { email: 'bob@example.test', password: 'Invoice-Bob-2026!' },
    undefined, 'http://127.0.0.1:5999')).status, 403);
  assert.equal((await post('session/sign-out', undefined, cookie, 'http://127.0.0.1:5999')).status, 403);
  assert.equal((await get('session', cookie)).status, 200);
  assert.equal((await post('session/sign-out', undefined, cookie)).status, 204);
  assert.equal((await get('session', cookie)).status, 401);
});
