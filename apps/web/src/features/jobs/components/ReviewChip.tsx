import type { InvoiceReview } from '../../review/api/review';
import { reviewLabels } from '../utils/job-status';
import { DetailIcon } from './DetailIcon';

const icons = { extracted: 'clock', corrected: 'edit', verified: 'check' } as const;

export function ReviewChip({ status }: { status: InvoiceReview['status'] }) {
  return <span className="review-chip" data-state={status}>
    <DetailIcon name={icons[status]} />{reviewLabels[status]}
  </span>;
}
