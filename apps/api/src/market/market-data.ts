import { BadRequestException, Injectable, NotFoundException, Optional } from '@nestjs/common';
import { DataSource } from 'typeorm';
import { monthPattern } from './release';

interface Release {
  snapshot: string;
  publisher: string;
  releaseLabel: string;
  retrievedOn: string;
  sourceUrl: string;
  basis: string;
  reuseNote: string;
  coverage: { first: string; last: string; count: number; missing: string[] };
  series: string;
  currency: string;
  unit: string;
  frequency: string;
}

const catalogue = `SELECT s.code AS series, s.title, s.basis, s.currency, s.unit, s.frequency,
  p.publisher, p.homepage, p.reuse_note AS reuseNote, CAST(p.checked_on AS CHAR) AS checkedOn,
  v.id AS snapshot, v.release_label AS releaseLabel, v.source_url AS sourceUrl,
  CAST(v.retrieved_on AS CHAR) AS retrievedOn, v.source_sha256 AS sourceSha256,
  v.format_version AS formatVersion, v.imported_at AS importedAt, v.coverage
  FROM market_series s
  JOIN market_sources p ON p.code = s.source_code
  LEFT JOIN market_snapshots v ON v.series_code = s.code`;

@Injectable()
export class MarketData {
  // The fictional in-memory store has no imported reference data.
  constructor(@Optional() private readonly db?: DataSource) {}

  list() {
    if (!this.db) return [];
    return this.db.query(catalogue + ' ORDER BY s.code, v.release_label DESC, v.imported_at DESC, v.id');
  }

  async release(id: string) {
    if (!this.db) throw new NotFoundException('Unknown market snapshot.');
    const [row] = await this.db.query<Release[]>(catalogue + ' WHERE v.id = ?', [id]);
    if (!row) throw new NotFoundException('Unknown market snapshot.');
    return row;
  }

  async observation(id: string, month: string) {
    if (!/^[a-f0-9]{64}$/.test(id) || !monthPattern.test(month)) {
      throw new BadRequestException('Choose a snapshot ID and a month in YYYY-MM format.');
    }
    if (!this.db) throw new NotFoundException('Unknown market snapshot.');
    const [row] = await this.db.query<(Release & { value: string | null })[]>(`SELECT release_info.*, CAST(o.amount AS CHAR) AS value
      FROM (${catalogue} WHERE v.id = ?) release_info
      LEFT JOIN market_observations o ON o.snapshot_id = release_info.snapshot AND o.period = ?`, [id, month]);
    if (!row) throw new NotFoundException('Unknown market snapshot.');
    return { ...row, month, available: row.value !== null };
  }
}
