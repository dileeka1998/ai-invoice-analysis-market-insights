// Run inside the API container. The optional two release IDs enable a read-only
// check against the locally imported market data using a fictional invoice.
require('reflect-metadata');
const assert = require('node:assert/strict');
const { randomUUID } = require('node:crypto');
const { DataSource } = require('typeorm');
const { loadConfig } = require('./dist/config.js');
const { MarketData } = require('./dist/market/market-data.js');
const { MappingRepository } = require('./dist/market/mapping.repository.js');
const { ComparisonService } = require('./dist/market/comparison.service.js');
const { MarketReportsService, MysqlMarketReports } = require('./dist/market/reports.service.js');
const { renderMarketReport } = require('./dist/market/report.js');

async function run() {
  const [, , commodity, fx] = process.argv;
  assert.equal(!!commodity, !!fx, 'Provide both snapshot IDs or neither.');
  const config = loadConfig().database;
  assert.ok(config);
  const db = new DataSource({ type: 'mysql', ...config, timezone: 'Z',
    extra: { allowPublicKeyRetrieval: config.allowPublicKeyRetrieval } });
  await db.initialize();
  const runner = db.createQueryRunner();
  try {
    await runner.connect();
    // Use a dedicated connection. No real upload, extraction or review rows are changed.
    await runner.query('CREATE TEMPORARY TABLE upload_jobs (id VARCHAR(36) PRIMARY KEY, owner_id VARCHAR(36), filename TEXT, status TEXT)');
    await runner.query('CREATE TEMPORARY TABLE extracted_invoices (job_id VARCHAR(36) PRIMARY KEY, record JSON)');
    await runner.query('CREATE TEMPORARY TABLE invoice_review_revisions (job_id VARCHAR(36), revision INT, created_at DATETIME, snapshot JSON, PRIMARY KEY(job_id, revision))');
    await runner.query('CREATE TEMPORARY TABLE test_mappings LIKE product_mappings');
    await runner.query('ALTER TABLE test_mappings RENAME TO product_mappings');
    await runner.query('CREATE TEMPORARY TABLE test_reports LIKE market_reports');
    await runner.query('ALTER TABLE test_reports RENAME TO market_reports');
    const manager = runner.manager;
    const mappings = new MappingRepository(manager);
    // MySQL cannot read a temporary table twice in one query. For this single
    // fictional job, select the latest revision directly instead of a subquery.
    const invoices = {
      async verified(owner) {
        const [row] = await runner.query(`SELECT j.id, j.filename, r.revision, r.created_at AS verifiedAt,
          r.snapshot, e.record FROM upload_jobs j JOIN invoice_review_revisions r ON r.job_id = j.id
          JOIN extracted_invoices e ON e.job_id = j.id WHERE j.owner_id = ? ORDER BY r.revision DESC LIMIT 1`, [owner]);
        return row?.snapshot.status === 'verified' ? [{ ...row, ...row.record }] : [];
      },
    };
    const market = new MarketData(manager);
    const api = new ComparisonService(invoices, mappings, market);
    const reports = new MarketReportsService(new MysqlMarketReports(manager), api, market);
    const ref = { id: randomUUID(), revision: 1, rowId: 0 };
    const field = (label, value) => ({ id: label, label, value, source: { pageIndex: 0 } });
    const record = {
      headerFields: [field('vendor_name', 'Example Foundry'), field('date_issue', '2026-01-15'), field('invoice_currency', 'LKR')],
      lineItems: [{ id: 0, fields: [field('line_item_description', 'Primary aluminium ingots 99.7%'),
        field('line_item_unit_price_gross', '1100'), field('line_item_quantity', '500'), field('line_item_units_of_measure', 'kg')] }],
    };
    const review = JSON.stringify({ status: 'verified', addedRows: 0, values: {} });
    await runner.query("INSERT INTO upload_jobs VALUES (?, 'alice', 'fictional.pdf', 'completed')", [ref.id]);
    await runner.query('INSERT INTO extracted_invoices VALUES (?, ?)', [ref.id, JSON.stringify(record)]);
    await runner.query('INSERT INTO invoice_review_revisions VALUES (?, 1, NOW(), ?)', [ref.id, review]);
    const decision = { product: 'primary-unalloyed-aluminium-ingot', purityPercent: 99.7,
      marketComparable: true, priceBasisComparable: true, evidence: 'Fictional grade and delivery certificate' };
    assert.equal((await api.compare('alice', ref, {})).reason, 'confirmation-required');
    await assert.rejects(api.change('bob', ref, decision), { status: 404 });
    await api.change('alice', ref, decision);
    await api.change('alice', ref, { ...decision, evidence: 'Updated test certificate' });
    const saved = await api.compare('alice', ref, {});
    assert.equal(saved.mapping.confirmation.evidence, 'Updated test certificate');
    assert.equal(saved.reason, 'commodity-snapshot-required');
    assert.equal(await mappings.find('bob', ref), null);
    const example = await api.view('alice', ref, { commodity, fx });
    const report = await reports.save('alice', { ...ref, name: 'Fixture', version: example.version,
      commodity, fx, ...(commodity && { end: '2026-01', selected: '2026-01' }) });
    assert.deepEqual(await reports.list('bob'), []);
    await assert.rejects(reports.open('bob', report.id), { status: 404 });
    if (commodity && fx) {
      assert.equal(example.status, 'matched', example.reason);
      assert.equal(example.month, '2026-01');
      console.log('Fictional January 2026 invoice with the selected releases:', JSON.stringify(example.comparison));
    }
    await api.change('alice', ref, null);
    const savedReport = await reports.open('alice', report.id);
    assert.equal(savedReport.snapshot.result.mapping.confirmation.evidence, 'Updated test certificate');
    const download = renderMarketReport(savedReport);
    assert.ok(download.includes('Updated test certificate'));
    if (commodity) {
      assert.deepEqual(savedReport.snapshot.result.comparison, example.comparison);
      assert.equal(savedReport.snapshot.trend.at(-1).value, example.commodity.value);
      assert.ok(download.includes(example.comparison.differencePercent + '%'));
    }
    await reports.remove('alice', report.id);
    assert.deepEqual(await reports.list('alice'), []);
    console.log('Passed private market report save, owner isolation, frozen export and deletion checks.');
    assert.equal(await mappings.find('alice', ref), null);
    await api.change('alice', ref, decision);
    await runner.query('INSERT INTO invoice_review_revisions VALUES (?, 2, NOW(), ?)', [ref.id, '{"status":"corrected"}']);
    await assert.rejects(api.compare('alice', ref, {}), { status: 404 });
    await assert.rejects(mappings.change('alice', ref, decision), { status: 409 });
    await runner.query('INSERT INTO invoice_review_revisions VALUES (?, 3, NOW(), ?)', [ref.id, review]);
    await assert.rejects(api.compare('alice', ref, {}), { status: 409 });
    assert.equal((await api.compare('alice', { ...ref, revision: 3 }, {})).reason, 'confirmation-required');
    console.log('Passed mapping, owner isolation, revocation, reopening and re-verification checks.');
  } finally {
    await runner.release();
    await db.destroy();
  }
}

run().catch(error => { console.error(error.message); process.exitCode = 1; });
