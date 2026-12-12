export interface Invoice {
  id: string;
  ownerId: string;
  number: string;
  supplier: string;
  issuedOn: string;
  amountMinor: number;
  currency: string;
}
