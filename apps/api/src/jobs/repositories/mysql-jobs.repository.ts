import { Injectable } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { QueryFailedError, Repository } from 'typeorm';
import { uploadJobEntity } from '../entities/upload-job.entity';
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

  findForOwner(ownerId: string, id: string) {
    return this.jobs.findOneBy({ ownerId, id });
  }
}
