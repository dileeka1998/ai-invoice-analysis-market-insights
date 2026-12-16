import { demoInvoices } from '../fixtures/demo-invoices';
import { InvoicesRepository } from './invoices.repository';

export class MemoryInvoicesRepository extends InvoicesRepository {
  // APP-01 fixtures have no extraction or verification history.
  async verified() { return []; }

  async findAllByOwner(ownerId: string) {
    return demoInvoices.filter(invoice => invoice.ownerId === ownerId)
      .sort((first, second) => second.issuedOn.localeCompare(first.issuedOn));
  }

  async findByOwnerAndId(ownerId: string, id: string) {
    return demoInvoices.find(invoice => invoice.ownerId === ownerId && invoice.id === id) ?? null;
  }
}
