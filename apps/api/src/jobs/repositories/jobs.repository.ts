import { ExtractedInvoice } from '../models/extracted-invoice';
import { NewUploadJob, UploadJob } from '../models/upload-job';

export interface SavedUpload {
  job: UploadJob;
  created: boolean;
}

export const JOB_LIST_LIMIT = 50;

export abstract class JobsRepository {
  abstract saveOnce(candidate: NewUploadJob): Promise<SavedUpload>;
  abstract listForOwner(ownerId: string): Promise<UploadJob[]>;
  abstract findExtractionForOwner(ownerId: string, id: string): Promise<ExtractedInvoice | null>;
  abstract findForOwner(ownerId: string, id: string): Promise<UploadJob | null>;
  abstract deleteForOwner(ownerId: string, id: string): Promise<'deleted' | 'missing' | 'processing'>;
}
