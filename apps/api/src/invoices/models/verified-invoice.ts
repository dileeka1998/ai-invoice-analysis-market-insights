import type { ExtractedInvoice } from '../../jobs/models/extracted-invoice';
import type { ReviewSnapshot } from '../../review/models/invoice-review';

export interface VerifiedSource {
  id: string;
  filename: string;
  revision: number;
  verifiedAt: Date;
  snapshot: ReviewSnapshot;
  headerFields: ExtractedInvoice['headerFields'];
  lineItems: ExtractedInvoice['lineItems'];
}

export interface VerifiedInvoice {
  id: string;
  filename: string;
  revision: number;
  verifiedAt: string;
  number: string | null;
  supplier: string | null;
  issuedOn: string | null;
  amount: string | null;
  currency: string | null;
  issues: string[];
}
