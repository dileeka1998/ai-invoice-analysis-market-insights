import { Fragment, useEffect, useState } from 'react';
import { ApiError } from '../../../shared/api/client';
import { fieldLabel } from '../../../shared/utils/field-label';
import { DetailIcon } from '../../jobs/components/DetailIcon';
import { getInvoice } from '../api/invoices';
import type { Invoice, InvoiceDetail, SupplierTotal } from '../api/invoices';
import { formatAmount, formatDate } from '../utils/format';

function LineItems({ invoice, onSessionExpired }: { invoice: Invoice; onSessionExpired: () => void }) {
  const [detail, setDetail] = useState<InvoiceDetail>();
  const [error, setError] = useState('');
  useEffect(() => {
    const abort = new AbortController();
    getInvoice(invoice.id, abort.signal).then(data => {
      if (abort.signal.aborted) return;
      if (data.revision !== invoice.revision) setError('This invoice has changed. Refresh the list.');
      else setDetail(data);
    }).catch(e => {
      if (abort.signal.aborted) return;
      if (e instanceof ApiError && e.status === 401) onSessionExpired();
      else setError('The verified details are unavailable. Refresh the list.');
    });
    return () => abort.abort();
  }, [invoice, onSessionExpired]);
  if (error) return <p role="alert">{error}</p>;
  if (!detail) return <p role="status">Loading line items…</p>;
  return <div className="verified-lines">
    <p>Verified {formatDate(detail.verifiedAt.slice(0, 10))} · Revision {detail.revision} · {detail.lineItems.length} line items</p>
    {detail.lineItems.length > 0 && <table aria-label="Verified line items">
      <thead><tr><th>Description</th><th>Quantity</th><th>Unit price</th><th>Amount</th></tr></thead>
      <tbody>{detail.lineItems.map(row => <tr key={row.id}>
        <td>{row.description ?? (row.otherFields.length ? null : '—')}
          {row.otherFields.map(field => <div key={field.id} className="other-value">
            <strong>{fieldLabel(field.label, field.printedLabel)}</strong> {field.value}
          </div>)}
        </td>
        <td data-label="Quantity">{row.quantity ?? '—'} {row.unit}</td>
        <td data-label="Unit price">{formatAmount(row.unitPrice, row.currency)}</td>
        <td data-label="Amount">{formatAmount(row.amount, row.currency)}</td>
      </tr>)}</tbody>
    </table>}
    <small>Missing or ambiguous values appear as a dash. Open the source to see all reviewed fields.</small>
  </div>;
}

export function InvoiceTable({ items, onSource, onSessionExpired }: {
  items: Invoice[]; onSource: (invoice: Invoice) => void; onSessionExpired: () => void;
}) {
  const [expanded, setExpanded] = useState<string>();
  return <table className="verified-table" aria-label="Verified invoices">
    <thead><tr><th>Invoice</th><th>Supplier</th><th>Issue date</th><th>Grand total</th><th>Supplier totals</th><th>Source</th></tr></thead>
    <tbody>{items.map(invoice => <Fragment key={invoice.id}>
      <tr>
        <th scope="row"><button type="button" aria-expanded={expanded === invoice.id} className="record-link"
          onClick={() => setExpanded(expanded === invoice.id ? undefined : invoice.id)}>
          <DetailIcon name="list" />{invoice.number || invoice.filename}
        </button>{invoice.number && <small>{invoice.filename}</small>}</th>
        <td data-label="Supplier">{invoice.supplier ?? '—'}</td>
        <td data-label="Issued">{formatDate(invoice.issuedOn)}</td>
        <td className="record-money" data-label="Total">{formatAmount(invoice.amount, invoice.currency)}</td>
        <td data-label="Totals">{invoice.issues.length
          ? <div><span className="record-flag">Excluded</span><small>Check {invoice.issues.join(' · ')}</small></div>
          : <span className="record-flag included">Included</span>}</td>
        <td><button type="button" className="secondary" onClick={() => onSource(invoice)}>
          <DetailIcon name="file" />View source</button></td>
      </tr>
      {expanded === invoice.id && <tr className="expanded-invoice"><td colSpan={6}>
        <LineItems invoice={invoice} onSessionExpired={onSessionExpired} />
      </td></tr>}
    </Fragment>)}</tbody>
  </table>;
}

export function SupplierTable({ groups, onSelect }: { groups: SupplierTotal[]; onSelect: (group: SupplierTotal) => void }) {
  return <table className="verified-table supplier-table" aria-label="Supplier totals">
    <thead><tr><th>Supplier</th><th>Invoices</th><th>Gross total</th><th>Contributing invoices</th></tr></thead>
    <tbody>{groups.map(group => <tr key={JSON.stringify([group.supplier, group.currency])}>
      <th scope="row">{group.supplier}</th><td data-label="Invoices">{group.count}</td>
      <td data-label="Gross total" className="record-money">{formatAmount(group.total, group.currency)}</td>
      <td><button type="button" className="secondary" onClick={() => onSelect(group)}>
        View invoices <DetailIcon name="arrow" /></button></td>
    </tr>)}</tbody>
  </table>;
}
