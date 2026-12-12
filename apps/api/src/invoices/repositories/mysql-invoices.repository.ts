import { Injectable } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { invoiceEntity } from '../entities/invoice.entity';
import { Invoice } from '../models/invoice';
import { InvoicesRepository } from './invoices.repository';

@Injectable()
export class MySqlInvoicesRepository extends InvoicesRepository {
  constructor(@InjectRepository(invoiceEntity) private readonly invoices: Repository<Invoice>) { super(); }

  findAllByOwner(ownerId: string) {
    return this.invoices.find({ where: { ownerId }, order: { issuedOn: 'DESC', id: 'ASC' } });
  }

  findByOwnerAndId(ownerId: string, id: string) {
    return this.invoices.findOneBy({ ownerId, id });
  }
}
