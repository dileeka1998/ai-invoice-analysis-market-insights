import { Invoice } from '../models/invoice';
import type { VerifiedSource } from '../models/verified-invoice';

export interface VerifiedSelection {
  id?: string;
  includeLineItems?: boolean;
}

export abstract class InvoicesRepository {
  abstract verified(ownerId: string, selection?: VerifiedSelection): Promise<VerifiedSource[]>;
  abstract findAllByOwner(ownerId: string): Promise<Invoice[]>;
  abstract findByOwnerAndId(ownerId: string, id: string): Promise<Invoice | null>;
}
