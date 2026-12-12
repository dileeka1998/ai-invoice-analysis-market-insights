import { EntitySchema } from 'typeorm';
import { Invoice } from '../models/invoice';

export const invoiceEntity = new EntitySchema<Invoice>({
  name: 'Invoice',
  tableName: 'invoices',
  columns: {
    id: { type: 'varchar', length: 36, primary: true },
    ownerId: { name: 'owner_id', type: 'varchar', length: 36 },
    number: { type: 'varchar', length: 50 },
    supplier: { type: 'varchar', length: 200 },
    issuedOn: { name: 'issued_on', type: 'date' },
    amountMinor: { name: 'amount_minor', type: 'int', unsigned: true },
    currency: { type: 'char', length: 3 },
  },
});
