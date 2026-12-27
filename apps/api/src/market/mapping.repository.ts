import { ConflictException, Injectable, NotFoundException, Optional } from '@nestjs/common';
import { DataSource } from 'typeorm';
import type { AluminiumConfirmation, RowRef } from './comparison.dto';

interface Mapping {
  confirmation: AluminiumConfirmation;
  confirmedAt: Date;
}

@Injectable()
export class MappingRepository {
  constructor(@Optional() private readonly db?: DataSource) {}

  async find(owner: string, ref: RowRef): Promise<Mapping | null> {
    if (!this.db) return null;
    const [row] = await this.db.query<Mapping[]>(`SELECT confirmation, confirmed_at AS confirmedAt
      FROM product_mappings WHERE reviewer_id = ? AND job_id = ? AND revision = ? AND row_id = ?`,
    [owner, ref.id, ref.revision, ref.rowId]);
    return row ?? null;
  }

  async change(owner: string, ref: RowRef, confirmation: AluminiumConfirmation | null) {
    if (!this.db) throw new NotFoundException('Verified invoice unavailable.');
    return this.db.transaction('READ COMMITTED', async manager => {
      // Review updates and upload deletion lock the same job before touching revisions.
      const [job] = await manager.query(`SELECT id FROM upload_jobs
        WHERE id = ? AND owner_id = ? AND status = 'completed' FOR UPDATE`, [ref.id, owner]);
      if (!job) throw new NotFoundException('Verified invoice unavailable.');
      const [latest] = await manager.query(`SELECT revision, JSON_UNQUOTE(JSON_EXTRACT(snapshot, '$.status')) AS status
        FROM invoice_review_revisions WHERE job_id = ? ORDER BY revision DESC LIMIT 1`, [ref.id]);
      if (latest?.revision !== ref.revision || latest.status !== 'verified') {
        throw new ConflictException('Review changed. Reload the verified invoice.');
      }
      if (!confirmation) {
        await manager.query(`DELETE FROM product_mappings
          WHERE reviewer_id = ? AND job_id = ? AND revision = ? AND row_id = ?`,
        [owner, ref.id, ref.revision, ref.rowId]);
        return null;
      }
      const confirmedAt = new Date();
      const json = JSON.stringify(confirmation);
      await manager.query(`INSERT INTO product_mappings
        (job_id, revision, row_id, reviewer_id, confirmed_at, confirmation)
        VALUES (?, ?, ?, ?, ?, ?)
        ON DUPLICATE KEY UPDATE confirmed_at = ?, confirmation = ?`,
      [ref.id, ref.revision, ref.rowId, owner, confirmedAt, json, confirmedAt, json]);
      return { confirmation, confirmedAt };
    });
  }
}
