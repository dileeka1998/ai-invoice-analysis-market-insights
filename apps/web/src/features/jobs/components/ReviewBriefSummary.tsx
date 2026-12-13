import type { InvoiceReview } from '../../review/api/review';

const reviewStatus = { extracted: 'Awaiting review', corrected: 'Corrections saved', verified: 'Verified' };

export function ReviewBriefSummary({ review, awaitingReview }: { review?: InvoiceReview; awaitingReview: boolean }) {
  if (awaitingReview) return <p role="status">Loading the latest invoice review…</p>;
  if (!review) return <p className="muted">The latest invoice review is unavailable.</p>;

  const fields = review.headerFields.filter(field => field.value.trim());
  const vendor = fields.find(field => field.label === 'vendor_name');
  const date = fields.find(field => field.label === 'date_issue');
  const total = fields.find(field => field.label === 'amount_total_gross') ?? fields.find(field =>
    /^(?:grand total|invoice total|total(?:\s*\(including tax\))?)[:\s]*$/i.test(field.custom?.printedLabel ?? field.printedLabel ?? ''));
  const currency = fields.find(field => field.label === 'invoice_currency') ?? fields.find(field =>
    /^(?:(?:invoice|billing) )?currency(?: code)?[:\s]*$/i.test(field.custom?.printedLabel ?? field.printedLabel ?? ''));
  const entries = [
    ['Review status', reviewStatus[review.status]],
    ['Vendor', vendor?.value],
    ['Invoice date', date?.value],
    ['Grand total', total?.value],
    ['Currency', currency?.value],
    ['Line items', review.lineItems.length],
  ] as const;
  return <section aria-label="Latest invoice review" className="job-brief-review">
    <h3>Invoice review</h3>
    <dl className="extraction-fields">
      {entries.map(([label, value]) => value !== undefined && <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
    </dl>
  </section>;
}
