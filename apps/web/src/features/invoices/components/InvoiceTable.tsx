import { useEffect, useRef } from 'react';
import type { Invoice } from '../api/invoices';
import { formatAmount, formatDate } from '../utils/format';

interface InvoiceTableProps {
  invoices: Invoice[];
  opening: boolean;
  returnFocusId?: string;
  onOpen: (id: string) => void;
}

export function InvoiceTable({ invoices, opening, returnFocusId, onOpen }: InvoiceTableProps) {
  const returnButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (returnFocusId) returnButton.current?.focus();
  }, [returnFocusId]);

  return <section className="records" aria-label="Invoice records" tabIndex={0} aria-busy={opening}>
    <table>
      <thead>
        <tr><th scope="col">Invoice</th><th scope="col">Supplier</th><th scope="col">Issued</th><th scope="col">Total</th></tr>
      </thead>
      <tbody>{invoices.map(invoice => <tr key={invoice.id}>
        <th scope="row">
          <button type="button" className="invoice-link" ref={invoice.id === returnFocusId ? returnButton : undefined}
            onClick={() => onOpen(invoice.id)} aria-disabled={opening}>
            {invoice.number}
          </button>
        </th>
        <td>{invoice.supplier}</td>
        <td>{formatDate(invoice.issuedOn)}</td>
        <td>{formatAmount(invoice)}</td>
      </tr>)}</tbody>
    </table>
  </section>;
}
