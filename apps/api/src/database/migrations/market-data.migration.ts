import { MigrationInterface, QueryRunner } from 'typeorm';

export class MarketData1765584000006 implements MigrationInterface {
  async up(db: QueryRunner) {
    await db.query(`CREATE TABLE IF NOT EXISTS market_sources (
      code VARCHAR(20) PRIMARY KEY,
      publisher VARCHAR(120) NOT NULL,
      homepage VARCHAR(500) NOT NULL,
      reuse_note VARCHAR(500) NOT NULL,
      checked_on DATE NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4`);
    await db.query(`CREATE TABLE IF NOT EXISTS market_series (
      code VARCHAR(40) PRIMARY KEY,
      source_code VARCHAR(20) NOT NULL,
      title VARCHAR(120) NOT NULL,
      basis VARCHAR(500) NOT NULL,
      currency CHAR(3) NOT NULL,
      unit VARCHAR(32) NOT NULL,
      frequency VARCHAR(12) NOT NULL,
      FOREIGN KEY (source_code) REFERENCES market_sources(code)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4`);
    await db.query(`CREATE TABLE IF NOT EXISTS market_snapshots (
      id CHAR(64) PRIMARY KEY,
      series_code VARCHAR(40) NOT NULL,
      release_label VARCHAR(10) NOT NULL,
      source_url VARCHAR(500) NOT NULL,
      retrieved_on DATE NOT NULL,
      source_sha256 CHAR(64) NOT NULL,
      format_version SMALLINT UNSIGNED NOT NULL,
      imported_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
      coverage JSON NOT NULL,
      INDEX market_releases (series_code, release_label, imported_at),
      FOREIGN KEY (series_code) REFERENCES market_series(code)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4`);
    await db.query(`CREATE TABLE IF NOT EXISTS market_observations (
      snapshot_id CHAR(64) NOT NULL,
      period CHAR(7) NOT NULL,
      amount DECIMAL(24,10) NOT NULL,
      PRIMARY KEY (snapshot_id, period),
      CHECK (amount > 0),
      FOREIGN KEY (snapshot_id) REFERENCES market_snapshots(id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4`);

    await db.query(`INSERT INTO market_sources (code, publisher, homepage, reuse_note, checked_on) VALUES
      ('wb', 'World Bank', 'https://www.worldbank.org/en/research/commodity-markets',
       'Attribute the World Bank and original providers. Check third-party LME terms before distribution.', '2026-12-27'),
      ('cbsl', 'Central Bank of Sri Lanka', 'https://www.cbsl.gov.lk/en/rates-and-indicators/exchange-rates',
       'Manual bulletin transcription. Redistribution terms unconfirmed.', '2026-12-27')
      ON DUPLICATE KEY UPDATE code = code`);
    await db.query(`INSERT INTO market_series (code, source_code, title, basis, currency, unit, frequency) VALUES
      ('wb-aluminium', 'wb', 'Pink Sheet aluminium',
       'LME unalloyed primary ingots, minimum 99.7% purity. Nominal monthly average. Cash before 2005, settlement from 2005.',
       'USD', 'metric tonne', 'monthly'),
      ('cbsl-lkr-per-usd', 'cbsl', 'Monthly Economic Indicators exchange rate',
       'Period average in Sri Lankan rupees per one US dollar, International Finance table, Rs./USD row.',
       'LKR', 'USD', 'monthly')
      ON DUPLICATE KEY UPDATE code = code`);
  }

  async down(db: QueryRunner) {
    for (const table of ['market_observations', 'market_snapshots', 'market_series', 'market_sources']) {
      await db.query('DROP TABLE ' + table);
    }
  }
}
