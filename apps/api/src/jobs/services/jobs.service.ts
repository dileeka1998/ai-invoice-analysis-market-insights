import { BadRequestException, ConflictException, Injectable, NotFoundException } from '@nestjs/common';
import type { Pipeline } from '../models/upload-job';
import type { JobPageDto } from '../dto/job-page.dto';
import { createHash, randomUUID } from 'node:crypto';
import { toPublicJob } from '../mappers/job.mapper';
import { JobsRepository } from '../repositories/jobs.repository';
import { UploadedInvoice, validateUpload } from '../utils/upload-file';

@Injectable()
export class JobsService {
  constructor(private readonly jobs: JobsRepository) {}

  capabilities() {
    const mode = process.env.EXTRACTION_PIPELINE || 'ocr-rules';
    const pipelines: Pipeline[] = ['ocr-rules'];
    if (mode === 'layoutlmv3' || (mode === 'ensemble' && process.env.LAYOUTLMV3_CHECKPOINT)) {
      pipelines.push('layoutlmv3');
    }
    if (mode === 'ensemble') pipelines.push('ensemble', 'ensemble-plus');
    return { pipelines, defaultPipeline: mode, canCompare: pipelines.includes('layoutlmv3') && mode === 'ensemble' };
  }

  async enqueue(ownerId: string, idempotencyKey: string, file: UploadedInvoice | undefined,
    requested?: string, compare = 'false') {
    const options = this.capabilities();
    const pipeline = options.pipelines.find(name => name === (requested ?? options.defaultPipeline));
    const compareMethods = compare === 'true';
    if (!pipeline || !['true', 'false'].includes(compare) || (compareMethods && !options.canCompare)) {
      throw new BadRequestException('The selected extraction options are unavailable.');
    }
    const invoice = validateUpload(file);
    const sha256 = createHash('sha256').update(invoice.content).digest('hex');
    const { job, created } = await this.jobs.saveOnce({
      ...invoice, id: randomUUID(), ownerId, idempotencyKey, sha256, pipeline, compareMethods,
      status: 'queued', createdAt: new Date(), processingDeadlineAt: null, failureReason: null,
    });
    if (!created && (job.sha256 !== sha256 || job.filename !== invoice.filename ||
        (job.pipeline !== null && job.pipeline !== pipeline) || job.compareMethods !== compareMethods)) {
      throw new ConflictException('This upload request was already used for a different file or extraction method.');
    }
    return { job: toPublicJob(job), created };
  }

  async list(ownerId: string) {
    // Preserve the original array response for existing clients.
    return (await this.page(ownerId, { page: 1, pageSize: 50 })).items;
  }

  async page(ownerId: string, query: JobPageDto) {
    const now = new Date();
    const { items, total, hasActive } = await this.jobs.listForOwner(ownerId, {
      ...query, search: query.search?.trim(),
    }, now);
    return { items: items.map(job => ({ ...toPublicJob(job, now), reviewStatus: job.reviewStatus })), total, hasActive };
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
