import { Injectable } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { QueryFailedError, Repository } from 'typeorm';
import { uploadJobEntity } from '../entities/upload-job.entity';
import { ExtractedInvoice } from '../models/extracted-invoice';
import { NewUploadJob } from '../models/upload-job';
import { JOB_LIST_LIMIT, JobsRepository, SavedUpload } from './jobs.repository';

@Injectable()
export class MySqlJobsRepository extends JobsRepository {
  constructor(@InjectRepository(uploadJobEntity) private readonly jobs: Repository<NewUploadJob>) { super(); }

  async saveOnce(candidate: NewUploadJob): Promise<SavedUpload> {
    try {
      await this.jobs.insert(candidate);
      return { job: candidate, created: true };
    } catch (error) {
      if (!(error instanceof QueryFailedError) || error.driverError.code !== 'ER_DUP_ENTRY') throw error;
      const job = await this.jobs.findOneBy({
        ownerId: candidate.ownerId, idempotencyKey: candidate.idempotencyKey,
      });
      if (!job) throw error;
      return { job, created: false };
    }
  }

  listForOwner(ownerId: string) {
    return this.jobs.find({ where: { ownerId }, order: { createdAt: 'DESC', id: 'DESC' }, take: JOB_LIST_LIMIT });
  }

  async findExtractionForOwner(ownerId: string, id: string): Promise<ExtractedInvoice | null> {
    const [row] = await this.jobs.query<{ record: ExtractedInvoice }[]>(`
      SELECT extracted.record FROM extracted_invoices extracted
      INNER JOIN upload_jobs job ON job.id = extracted.job_id
      WHERE job.owner_id = ? AND job.id = ? AND job.status = 'completed'
    `, [ownerId, id]);
    return row?.record ?? null;
  }

  findForOwner(ownerId: string, id: string) {
    return this.jobs.findOneBy({ ownerId, id });
  }

  async deleteForOwner(ownerId: string, id: string) {
    return this.jobs.manager.transaction('READ COMMITTED', async manager => {
      const [job] = await manager.query<{ lockedByWorker: number }[]>(`
        SELECT (status = 'processing' AND (processing_deadline_at IS NULL OR processing_deadline_at > UTC_TIMESTAMP(3))) AS lockedByWorker
        FROM upload_jobs WHERE id = ? AND owner_id = ? FOR UPDATE
      `, [id, ownerId]);
      if (!job) return 'missing' as const;
      if (Number(job.lockedByWorker)) return 'processing' as const;
      await manager.query('DELETE FROM invoice_review_revisions WHERE job_id = ?', [id]);
      await manager.query('DELETE FROM extracted_invoices WHERE job_id = ?', [id]);
      await manager.query('DELETE FROM extraction_predictions WHERE job_id = ?', [id]);
      await manager.query('DELETE FROM upload_jobs WHERE id = ? AND owner_id = ?', [id, ownerId]);
      return 'deleted' as const;
    });
  }
}
