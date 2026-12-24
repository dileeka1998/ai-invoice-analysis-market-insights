import { Injectable } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { invoiceEntity } from '../entities/invoice.entity';
import type { VerifiedSource } from '../models/verified-invoice';
import { Invoice } from '../models/invoice';
import { InvoicesRepository, type VerifiedSelection } from './invoices.repository';

@Injectable()
export class MySqlInvoicesRepository extends InvoicesRepository {
  constructor(@InjectRepository(invoiceEntity) private readonly invoices: Repository<Invoice>) { super(); }

  verified(ownerId: string, { id, includeLineItems }: VerifiedSelection = {}) {
    // Select the newest revision first. A later reopen must supersede verification.
    // Only details and product prices need rows. Never read file bytes or comparison runs.
    return this.invoices.query<VerifiedSource[]>(`
      SELECT j.id, j.filename, r.revision, r.created_at AS verifiedAt, r.snapshot,
        JSON_EXTRACT(e.record, '$.headerFields') AS headerFields,
        ${includeLineItems ? "JSON_EXTRACT(e.record, '$.lineItems')" : 'JSON_ARRAY()'} AS lineItems
      FROM upload_jobs j
      JOIN extracted_invoices e ON e.job_id = j.id
      JOIN invoice_review_revisions r ON r.job_id = j.id
        AND r.revision = (SELECT MAX(last_rev.revision) FROM invoice_review_revisions last_rev
                          WHERE last_rev.job_id = j.id)
      WHERE j.owner_id = ? AND j.status = 'completed' ${id ? 'AND j.id = ?' : ''}
        AND JSON_UNQUOTE(JSON_EXTRACT(r.snapshot, '$.status')) = 'verified'
      ORDER BY r.created_at DESC, j.id DESC
    `, id ? [ownerId, id] : [ownerId]);
  }

  findAllByOwner(ownerId: string) {
    return this.invoices.find({ where: { ownerId }, order: { issuedOn: 'DESC', id: 'ASC' } });
  }

  findByOwnerAndId(ownerId: string, id: string) {
    return this.invoices.findOneBy({ ownerId, id });
  }
}
