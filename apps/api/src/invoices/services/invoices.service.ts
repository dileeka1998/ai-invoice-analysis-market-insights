import { Injectable, NotFoundException } from '@nestjs/common';
import { toPublicInvoice } from '../mappers/invoice.mapper';
import { InvoicesRepository } from '../repositories/invoices.repository';

@Injectable()
export class InvoicesService {
  constructor(private readonly invoices: InvoicesRepository) {}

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
