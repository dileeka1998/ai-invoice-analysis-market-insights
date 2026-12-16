import { ExtractedInvoice } from '../models/extracted-invoice';
import type { JobPageDto } from '../dto/job-page.dto';
import { NewUploadJob, UploadJob } from '../models/upload-job';

export interface SavedUpload {
  job: UploadJob;
  created: boolean;
}

export interface JobPage {
  items: UploadJob[];
  total: number;
  hasActive: boolean;
}

export abstract class JobsRepository {
  abstract saveOnce(candidate: NewUploadJob): Promise<SavedUpload>;
  abstract listForOwner(ownerId: string, query: JobPageDto, now: Date): Promise<JobPage>;
  abstract findExtractionForOwner(ownerId: string, id: string): Promise<ExtractedInvoice | null>;
  abstract findForOwner(ownerId: string, id: string): Promise<UploadJob | null>;
  abstract deleteForOwner(ownerId: string, id: string): Promise<'deleted' | 'missing' | 'processing'>;
}
