import { useState } from 'react';
import { DetailIcon } from './DetailIcon';
import { LineTable } from './InvoiceValues';
import type { InvoiceReview } from '../../review/api/review';
import { ReviewChip } from './ReviewChip';
import { BannerWaves } from '../../../shared/ui/BannerWaves';

export function ReviewBriefSummary({ review, awaitingReview }: { review?: InvoiceReview; awaitingReview: boolean }) {
  const [expanded, setExpanded] = useState(false);
  if (awaitingReview) return <p role="status">Loading the latest invoice review…</p>;
  if (!review) return <p className="muted">The latest invoice review is unavailable.</p>;

  const fields = review.headerFields.filter(field => field.value.trim());
  const vendor = fields.find(field => field.label === 'vendor_name');
  const date = fields.find(field => field.label === 'date_issue');
  const total = fields.find(field => field.label === 'amount_total_gross') ?? fields.find(field =>
    /^(?:grand total|invoice total|total(?:\s*\(including tax\))?)[:\s]*$/i.test(field.custom?.printedLabel ?? field.printedLabel ?? ''));
  const currency = fields.find(field => field.label === 'invoice_currency') ?? fields.find(field =>
    /^(?:(?:invoice|billing) )?currency(?: code)?[:\s]*$/i.test(field.custom?.printedLabel ?? field.printedLabel ?? ''));
  const number = fields.find(field => field.label === 'document_id');
  const items = review.lineItems.map(row => ({ ...row, fields: row.fields.filter(f => f.value.trim()) }));
  const previewSize = 5;
  return <>
    <section aria-label="Latest invoice review" className="workspace-banner job-brief-review">
      <BannerWaves />
      <div className="brief-identity">
        <div><span className="brief-caption"><DetailIcon name="vendor" />Vendor</span>
          <h2>{vendor?.value || 'Vendor missing'}</h2></div>
        <div className="brief-total"><span className="brief-caption">Grand total</span>
          <strong>{total?.value || 'Missing'}</strong></div>
      </div>
      <dl>
        <div><dt>Invoice number</dt><dd>{number?.value || '—'}</dd></div>
        <div><dt>Invoice date</dt><dd>{date?.value || '—'}</dd></div>
        <div><dt>Currency</dt><dd>{currency?.value || '—'}</dd></div>
        <div><dt>Pages</dt><dd>{review.pageCount}</dd></div>
        <div><dt>Review status</dt><dd><ReviewChip status={review.status} /></dd></div>
      </dl>
    </section>
    <section className="workspace-panel preview-panel">
      <h2><DetailIcon name="list" />Line items <span className="field-count">{items.length}</span></h2>
      <LineTable items={expanded ? items : items.slice(0, previewSize)} />
      {items.length > previewSize && <button type="button" className="expand-lines" aria-expanded={expanded}
        onClick={() => setExpanded(!expanded)}>
        {expanded ? 'Show fewer items' : `Show all ${items.length} line items`}
      </button>}
    </section>
  </>;
}
