import { Injectable, NotFoundException, Optional } from '@nestjs/common';
import { DataSource, EntityManager } from 'typeorm';
import type { ExtractedInvoice } from '../../jobs/models/extracted-invoice';
import type { MediaType } from '../../jobs/models/upload-job';
import type { ReviewChange, ReviewRevision, ReviewSnapshot } from '../models/invoice-review';

export interface ReviewData {
  extracted: ExtractedInvoice;
  snapshot: ReviewSnapshot;
  history: ReviewRevision[];
}

@Injectable()
export class InvoiceReviewRepository {
  constructor(@Optional() private readonly database?: DataSource) {}

  async read(ownerId: string, jobId: string): Promise<ReviewData> {
    return this.load(this.manager(), ownerId, jobId);
  }

  async source(ownerId: string, jobId: string) {
    const [source] = await this.manager().query<{ mediaType: MediaType; content: Buffer }[]>(`
      SELECT job.media_type AS mediaType, job.content FROM upload_jobs job
      INNER JOIN extracted_invoices extracted ON extracted.job_id = job.id
      WHERE job.id = ? AND job.owner_id = ? AND job.status = 'completed'
    `, [jobId, ownerId]);
    if (!source) throw new NotFoundException('Invoice review unavailable.');
    return source;
  }

  async append(ownerId: string, jobId: string, update: (data: ReviewData) => {
    snapshot: ReviewSnapshot;
    changes: ReviewChange[];
  }): Promise<ReviewData> {
    return this.manager().transaction('READ COMMITTED', async manager => {
      const current = await this.load(manager, ownerId, jobId, true);
      const { snapshot, changes } = update(current);
      if (changes.length === 0) return current;
      const revision = (current.history[0]?.revision ?? 0) + 1;
      const createdAt = new Date();
      await manager.query(`
        INSERT INTO invoice_review_revisions (job_id, revision, actor_id, created_at, snapshot, changes)
        VALUES (?, ?, ?, ?, ?, ?)
      `, [jobId, revision, ownerId, createdAt, JSON.stringify(snapshot), JSON.stringify(changes)]);
      return {
        extracted: current.extracted, snapshot,
        history: [{ revision, actorId: ownerId, createdAt: createdAt.toISOString(), changes }, ...current.history].slice(0, 20),
      };
    });
  }

  private manager() {
    if (!this.database) throw new NotFoundException('Invoice review unavailable.');
    return this.database.manager;
  }

  private async load(manager: EntityManager, ownerId: string, jobId: string, lock = false): Promise<ReviewData> {
    if (lock) {
      const [job] = await manager.query(`
        SELECT id FROM upload_jobs WHERE id = ? AND owner_id = ? AND status = 'completed' FOR UPDATE
      `, [jobId, ownerId]);
      if (!job) throw new NotFoundException('Invoice review unavailable.');
    }
    const [row] = await manager.query<{ record: ExtractedInvoice }[]>(`
      SELECT extracted.record FROM extracted_invoices extracted
      INNER JOIN upload_jobs job ON job.id = extracted.job_id
      WHERE job.id = ? AND job.owner_id = ? AND job.status = 'completed'
    `, [jobId, ownerId]);
    if (!row) throw new NotFoundException('Invoice review unavailable.');

    const history = await manager.query<ReviewRevision[]>(`
      SELECT revision, actor_id AS actorId, DATE_FORMAT(created_at, '%Y-%m-%dT%H:%i:%s.%fZ') AS createdAt, changes
      FROM invoice_review_revisions WHERE job_id = ?
      ORDER BY revision DESC LIMIT 20
    `, [jobId]);
    const [latest] = history.length ? await manager.query<{ snapshot: ReviewSnapshot }[]>(`
      SELECT snapshot FROM invoice_review_revisions WHERE job_id = ? AND revision = ?
    `, [jobId, history[0].revision]) : [];
    return { extracted: row.record, snapshot: latest?.snapshot ?? { values: {}, addedRows: 0 }, history };
  }
}
