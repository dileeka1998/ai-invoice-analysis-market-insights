import 'reflect-metadata';
import { DataSource, QueryFailedError } from 'typeorm';
import { loadConfig } from '../config';
import { parseRelease, type Release } from './release';

// Only this local operator command writes market data. Never start the web
// application, seed users or run migrations as a side effect of an import.
export async function storeRelease(db: DataSource, item: Release) {
  return db.transaction(async manager => {
    try {
      await manager.query(`INSERT INTO market_snapshots
        (id, series_code, release_label, source_url, retrieved_on, source_sha256, format_version, coverage)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)`,
      [item.id, item.series, item.release, item.url, item.retrieved, item.sha256, item.format, JSON.stringify(item.coverage)]);
    } catch (error) {
      // The sole unique key is the content ID. A concurrent identical import
      // waits for the first transaction to finish before returning this error.
      if (error instanceof QueryFailedError && error.driverError.code === 'ER_DUP_ENTRY') return 'unchanged';
      throw error;
    }
    const rows = item.observations.map(point => [item.id, point.month, point.value]);
    await manager.query('INSERT INTO market_observations (snapshot_id, period, amount) VALUES ?', [rows]);
    return 'imported';
  });
}

async function main() {
  let raw = '';
  process.stdin.setEncoding('utf8');
  for await (const chunk of process.stdin) {
    raw += chunk;
    if (raw.length > 256_000) throw Error('Import exceeds the size limit.');
  }
  const item = parseRelease(JSON.parse(raw.trim()));
  const { id, series, release, coverage } = item;
  if (process.argv[2] === '--check') {
    console.log(JSON.stringify({ status: 'validated', id, series, release, coverage }));
    return;
  }
  if (process.argv[2] !== '--apply') throw Error('Choose --check or --apply.');
  const config = loadConfig().database;
  if (!config) throw Error('Market imports require MySQL.');
  const db = new DataSource({
    type: 'mysql', host: config.host, port: config.port, username: config.username,
    password: config.password, database: config.database, timezone: 'Z',
    extra: { allowPublicKeyRetrieval: config.allowPublicKeyRetrieval },
  });
  await db.initialize();
  try {
    const status = await storeRelease(db, item);
    console.log(JSON.stringify({ status, id, series, release, coverage }));
  } finally {
    await db.destroy();
  }
}

if (require.main === module) {
  main().catch(error => {
    if (error instanceof QueryFailedError) console.error('Market import failed. Check the API migration and database.', error.driverError.code);
    else console.error(error instanceof SyntaxError ? 'Expected one prepared JSON release.' : error.message);
    process.exitCode = 1;
  });
}
