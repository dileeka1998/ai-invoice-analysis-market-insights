import { useEffect, useState } from 'react';
import { ApiError } from '../../../shared/api/client';
import { getReview, getSource } from '../../review/api/review';
import { ReviewSource } from '../../review/components/ReviewSource';
import '../../review/components/review.css';
import { sourceSelection } from './evidence';
import type { Contributor, Evidence } from './evidence';

type Preview = NonNullable<ReturnType<typeof sourceSelection>> & { file: Blob; pageCount: number };

export default function SourcePreview({ entry, field, onSessionExpired, onRefresh }: {
  entry: Contributor;
  field: Evidence['field'];
  onSessionExpired: () => void;
  onRefresh: () => void;
}) {
  const [preview, setPreview] = useState<Preview>();
  const [failure, setFailure] = useState<'stale' | 'unavailable'>();
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function load() {
      const review = await getReview(entry.invoice.id, signal);
      if (signal.aborted) return;
      const selection = sourceSelection(entry, review, field);
      if (!selection) return setFailure('stale');
      const file = await getSource(entry.invoice.id, signal);
      if (!signal.aborted) setPreview({ ...selection, file, pageCount: review.pageCount });
    }
    load().catch(error => {
      if (signal.aborted) return;
      if (error instanceof ApiError && error.status === 401) onSessionExpired();
      else setFailure(error instanceof ApiError && error.status === 404 ? 'stale' : 'unavailable');
    });
    return () => controller.abort();
  }, [entry, field, onSessionExpired, attempt]);

  function retry() {
    setFailure(undefined);
    setAttempt(value => value + 1);
  }

  if (failure === 'stale') return <div role="alert" className="error">
    <p>This review changed or is no longer verified. Refresh to see current results.</p>
    <button type="button" className="secondary" onClick={onRefresh}>Refresh analytics</button>
  </div>;
  if (failure) return <div role="alert" className="error">
    <p>Unable to load the original invoice.</p>
    <button type="button" className="secondary" onClick={retry}>Retry preview</button>
  </div>;
  if (!preview) return <p role="status">Checking review and loading original invoice…</p>;

  return <>
    <p className="evidence-caption">Verified revision {entry.invoice.revision}
      {entry.row && ' · Line item ID ' + entry.row.id + ' · ' + entry.row.description}
      {!preview.linked && ' · No source location recorded for this value.'}
    </p>
    <ReviewSource job={entry.invoice} file={preview.file} page={preview.page} pageCount={preview.pageCount}
      selected={preview.selected} sourceError={false} onRetry={retry} readOnly
      onPageChange={page => setPreview({ ...preview, page })} />
  </>;
}
