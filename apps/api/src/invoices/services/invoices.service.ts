import { Injectable, NotFoundException } from '@nestjs/common';
import { toPublicInvoice } from '../mappers/invoice.mapper';
import { InvoicesRepository } from '../repositories/invoices.repository';
import type { VerifiedQuery } from '../dto/verified-query.dto';
import { normalizedRows, project } from '../mappers/verified-invoice';
import { verifiedSummary } from './verified-summary';

@Injectable()
export class InvoicesService {
  constructor(private readonly invoices: InvoicesRepository) {}

  async verified(userId: string, query: VerifiedQuery) {
    return verifiedSummary(await this.invoices.verified(userId), query);
  }

  async verifiedDetail(userId: string, id: string) {
    const [source] = await this.invoices.verified(userId, { id, includeLineItems: true });
    if (!source || source.snapshot.status !== 'verified') throw new NotFoundException('Verified invoice unavailable.');
    const result = project(source);
    return { ...result.invoice, totalFieldId: result.totalFieldId, lineItems: normalizedRows(result) };
  }

  async list(userId: string) {
    return (await this.invoices.findAllByOwner(userId)).map(toPublicInvoice);
  }

  async detail(userId: string, id: string) {
    if (id.length > 36) throw new NotFoundException('Invoice unavailable.');
    const invoice = await this.invoices.findByOwnerAndId(userId, id);
    if (!invoice) throw new NotFoundException('Invoice unavailable.');
    return toPublicInvoice(invoice);
  }
}
