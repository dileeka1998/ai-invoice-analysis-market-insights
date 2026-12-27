// Pipe into the running API container. Temporary tables shadow the production
// names on this one connection and disappear when the connection closes.
require('reflect-metadata');
const assert = require('node:assert/strict');
const { DataSource } = require('typeorm');
const { loadConfig } = require('./dist/config.js');
const { parseRelease } = require('./dist/market/release.js');
const { storeRelease } = require('./dist/market/import.js');
const { MarketController } = require('./dist/market/market.controller.js');

async function verify() {
  const config = loadConfig().database;
  assert.ok(config);
  const db = new DataSource({ type: 'mysql', ...config, timezone: 'Z',
    extra: { allowPublicKeyRetrieval: config.allowPublicKeyRetrieval } });
  await db.initialize();
  const runner = db.createQueryRunner();
  try {
    await runner.connect();
    for (const [table, key] of [['market_snapshots', 'id'], ['market_observations', 'snapshot_id, period']]) {
      await runner.query('CREATE TEMPORARY TABLE test_' + table + ' AS SELECT * FROM ' + table + ' WHERE 1=0');
      await runner.query('ALTER TABLE test_' + table + ' ADD PRIMARY KEY (' + key + ')');
      await runner.query('ALTER TABLE test_' + table + ' RENAME TO ' + table);
    }
    const connection = runner.manager;
    const read = new MarketController(connection);
    const input = {
      format: 1, series: 'wb-aluminium', sha256: 'f'.repeat(64), bulletin: null,
      release: '2024-04-01', retrieved: '2024-04-15',
      points: [{ month: '2024-01', value: '12345678912345.0123456789' }, { month: '2024-03', value: '12' }],
    };
    const first = parseRelease(input);
    const revised = parseRelease({ ...input, sha256: 'e'.repeat(64), points: [{ month: '2024-01', value: '15' }] });
    assert.equal(await storeRelease(connection, first), 'imported');
    assert.equal(await storeRelease(connection, first), 'unchanged');
    assert.equal(await storeRelease(connection, revised), 'imported');
    assert.equal((await read.observation(first.id, '2024-01')).value, input.points[0].value);
    assert.equal((await read.observation(revised.id, '2024-01')).value, '15.0000000000');
    assert.equal((await read.observation(first.id, '2024-02')).available, false);
    // Force a failure after the snapshot insert to verify transaction rollback.
    const bad = parseRelease({ ...input, sha256: 'd'.repeat(64) });
    bad.observations.push(bad.observations[0]);
    await assert.rejects(storeRelease(connection, bad), err => err.driverError?.code === 'ER_DUP_ENTRY');
    await assert.rejects(read.observation(bad.id, '2024-01'), { status: 404 });
    assert.equal((await read.list()).filter(row => row.snapshot).length, 2);
    console.log('Passed MySQL revision, idempotency, decimal precision, gap and rollback checks.');
  } finally {
    await runner.release();
    await db.destroy();
  }
}

verify().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
