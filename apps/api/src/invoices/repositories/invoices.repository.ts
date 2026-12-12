import { Invoice } from '../models/invoice';

export abstract class InvoicesRepository {
  abstract findAllByOwner(ownerId: string): Promise<Invoice[]>;
  abstract findByOwnerAndId(ownerId: string, id: string): Promise<Invoice | null>;
}
