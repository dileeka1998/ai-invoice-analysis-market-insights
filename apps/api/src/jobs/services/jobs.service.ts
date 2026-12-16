import { ConflictException, Injectable, NotFoundException } from '@nestjs/common';
import { createHash, randomUUID } from 'node:crypto';
import { toPublicJob } from '../mappers/job.mapper';
import { JobsRepository } from '../repositories/jobs.repository';
import { UploadedInvoice, validateUpload } from '../utils/upload-file';

@Injectable()
export class JobsService {
  constructor(private readonly jobs: JobsRepository) {}

  async enqueue(ownerId: string, idempotencyKey: string, file: UploadedInvoice | undefined) {
    const invoice = validateUpload(file);
    const sha256 = createHash('sha256').update(invoice.content).digest('hex');
    const { job, created } = await this.jobs.saveOnce({
      ...invoice, id: randomUUID(), ownerId, idempotencyKey, sha256,
      status: 'queued', createdAt: new Date(), processingDeadlineAt: null, failureReason: null,
    });
    if (!created && (job.sha256 !== sha256 || job.filename !== invoice.filename)) {
      throw new ConflictException('This upload request was already used for a different file.');
    }
    return { job: toPublicJob(job), created };
  }

  async list(ownerId: string) {
    const now = new Date();
    return (await this.jobs.listForOwner(ownerId)).map(job => toPublicJob(job, now));
  }

  async extraction(ownerId: string, id: string) {
    const record = await this.jobs.findExtractionForOwner(ownerId, id);
    if (!record) throw new NotFoundException('Extraction result unavailable.');
    return record;
  }

  async detail(ownerId: string, id: string) {
    const job = await this.jobs.findForOwner(ownerId, id);
    if (!job) throw new NotFoundException('Upload job unavailable.');
    return toPublicJob(job);
  }

  async remove(ownerId: string, id: string) {
    const result = await this.jobs.deleteForOwner(ownerId, id);
    if (result === 'missing') throw new NotFoundException('Upload job unavailable.');
    if (result === 'processing') throw new ConflictException('Wait for extraction to finish before deleting this upload.');
  }
}
