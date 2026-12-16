import { NewUploadJob } from '../models/upload-job';
import type { JobPageDto } from '../dto/job-page.dto';
import { toPublicJob } from '../mappers/job.mapper';
import { JobsRepository } from './jobs.repository';

export class MemoryJobsRepository extends JobsRepository {
  private readonly jobs = new Map<string, NewUploadJob>();

  async saveOnce(candidate: NewUploadJob) {
    const key = `${candidate.ownerId}:${candidate.idempotencyKey}`;
    const existing = this.jobs.get(key);
    if (existing) return { job: existing, created: false };
    this.jobs.set(key, candidate);
    return { job: candidate, created: true };
  }

  async listForOwner(ownerId: string, query: JobPageDto, now: Date) {
    const search = query.search?.toLowerCase();
    const scope = [...this.jobs.values()].filter(job => job.ownerId === ownerId &&
      (!search || job.filename.toLowerCase().includes(search)) &&
      (!query.pipeline || job.pipeline === query.pipeline));
    const hasActive = scope.some(job => ['queued', 'processing'].includes(toPublicJob(job, now).status));
    const matches = scope.filter(job => !query.status || toPublicJob(job, now).status === query.status)
      .map(job => ({ ...job, reviewStatus: job.status === 'completed' ? job.reviewStatus ?? 'extracted' : null }))
      .filter(job => !query.reviewStatus || job.reviewStatus === query.reviewStatus)
      .sort((first, second) => second.createdAt.getTime() - first.createdAt.getTime() ||
        second.id.localeCompare(first.id));
    const start = (query.page - 1) * query.pageSize;
    return { items: matches.slice(start, start + query.pageSize), total: matches.length, hasActive };
  }

  async findExtractionForOwner() {
    return null;
  }

  async findForOwner(ownerId: string, id: string) {
    return [...this.jobs.values()].find(job => job.ownerId === ownerId && job.id === id) ?? null;
  }

  async deleteForOwner(ownerId: string, id: string) {
    const entry = [...this.jobs].find(([, job]) => job.ownerId === ownerId && job.id === id);
    if (!entry) return 'missing' as const;
    const [key, job] = entry;
    if (job.status === 'processing' && (!job.processingDeadlineAt || job.processingDeadlineAt.getTime() > Date.now())) {
      return 'processing' as const;
    }
    this.jobs.delete(key);
    return 'deleted' as const;
  }
}
