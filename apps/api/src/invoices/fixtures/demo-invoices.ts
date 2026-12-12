import { Invoice } from '../models/invoice';

export const demoInvoices: Invoice[] = [
  { id: 'inv-1001', ownerId: 'alice', number: 'INV-1001', supplier: 'Colombo Paper Co.', issuedOn: '2026-12-08', amountMinor: 2450000, currency: 'LKR' },
  { id: 'inv-1002', ownerId: 'alice', number: 'INV-1002', supplier: 'Harbour Office Supply', issuedOn: '2026-12-02', amountMinor: 876000, currency: 'LKR' },
  { id: 'inv-2001', ownerId: 'bob', number: 'INV-2001', supplier: 'Galle Studio Goods', issuedOn: '2026-12-05', amountMinor: 1600000, currency: 'LKR' },
];
