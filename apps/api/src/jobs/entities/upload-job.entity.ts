import { EntitySchema } from 'typeorm';
import { NewUploadJob } from '../models/upload-job';

// Mirror toInvoiceReview. Older revisions without a status represent corrections.
// The (job_id, revision) primary key supports a single latest-revision lookup.
export function reviewStatusSql(alias: string) {
  return `CASE WHEN ${alias}.status = 'completed' THEN COALESCE((
    SELECT COALESCE(JSON_UNQUOTE(JSON_EXTRACT(r.snapshot, '$.status')), 'corrected')
    FROM invoice_review_revisions r WHERE r.job_id = ${alias}.id
    ORDER BY r.revision DESC LIMIT 1
  ), 'extracted') END`;
}

export const uploadJobEntity = new EntitySchema<NewUploadJob>({
  name: 'UploadJob',
  tableName: 'upload_jobs',
  columns: {
    id: { type: 'varchar', length: 36, primary: true },
    ownerId: { name: 'owner_id', type: 'varchar', length: 36 },
    idempotencyKey: { name: 'idempotency_key', type: 'char', length: 36 },
    filename: { type: 'varchar', length: 200 },
    pipeline: { type: 'varchar', length: 16, nullable: true },
    compareMethods: { name: 'compare_methods', type: 'boolean', default: false },
    mediaType: { name: 'media_type', type: 'varchar', length: 32 },
    byteLength: { name: 'byte_length', type: 'int', unsigned: true },
    sha256: { type: 'char', length: 64 },
    status: { type: 'varchar', length: 16 },
    reviewStatus: { type: 'varchar', virtualProperty: true, select: false, query: reviewStatusSql },
    createdAt: { name: 'created_at', type: 'datetime', precision: 3 },
    processingDeadlineAt: { name: 'processing_deadline_at', type: 'datetime', precision: 3, nullable: true },
    failureReason: { name: 'failure_reason', type: 'varchar', length: 200, nullable: true },
    content: { type: 'longblob', select: false },
  },
});
