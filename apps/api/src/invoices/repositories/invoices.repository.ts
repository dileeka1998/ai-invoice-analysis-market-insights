import { Invoice } from '../models/invoice';
import type { VerifiedSource } from '../models/verified-invoice';

export abstract class InvoicesRepository {
  abstract verified(ownerId: string, id?: string): Promise<VerifiedSource[]>;
  abstract findAllByOwner(ownerId: string): Promise<Invoice[]>;
  abstract findByOwnerAndId(ownerId: string, id: string): Promise<Invoice | null>;
}
