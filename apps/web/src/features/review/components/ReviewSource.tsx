import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import type { UploadJob } from '../../jobs/api/jobs';
import type { ReviewField } from '../api/review';
import { fieldLabel } from '../../../shared/utils/field-label';

const PdfSource = lazy(() => import('./PdfSource'));

function ImageSource({ file, children }: { file: Blob; children: ReactNode }) {
  const [url, setUrl] = useState<string>();
  const [error, setError] = useState(false);
  useEffect(() => {
    const objectUrl = URL.createObjectURL(file);
    setUrl(objectUrl);
    return () => URL.revokeObjectURL(objectUrl);
  }, [file]);
  if (error) return <p role="alert">The original image could not be displayed.</p>;
  return url && <div className="review-page">
    <img alt="Original invoice image, page 1" src={url} onError={() => setError(true)} />
    {children}
  </div>;
}

function SourceHighlight({ field, zoom }: { field: ReviewField; zoom: number }) {
  const highlight = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const box = highlight.current;
    const viewport = box?.closest('.source-viewport');
    if (!box || !viewport) return;
    const bounds = box.getBoundingClientRect();
    const visible = viewport.getBoundingClientRect();
    viewport.scrollBy({
      top: bounds.top - visible.top - (visible.height - bounds.height) / 2,
      left: bounds.left - visible.left - (visible.width - bounds.width) / 2,
    });
  }, [field, zoom]);
  if (!field.source) return null;
  const [left, top, right, bottom] = field.source.bbox;
  return <span ref={highlight} aria-hidden="true" className="source-highlight" style={{
    left: `${left * 100}%`, top: `${top * 100}%`,
    width: `${(right - left) * 100}%`, height: `${(bottom - top) * 100}%`,
  }} />;
}

export function ReviewSource({ job, file, page, pageCount, selected, onPageChange, sourceError, onRetry }: {
  job: UploadJob;
  file?: Blob;
  page: number;
  pageCount: number;
  selected?: ReviewField;
  onPageChange: (page: number) => void;
  sourceError: boolean;
  onRetry: () => void;
}) {
  const [zoom, setZoom] = useState(100);
  const source = selected?.source;
  const box = source && source.pageIndex + 1 === page ? source.bbox : null;
  const highlight = box && selected && <SourceHighlight field={selected} zoom={zoom} />;

  return <section className="review-source" aria-labelledby="review-source-heading">
    <div className="review-pane-heading">
      <h2 id="review-source-heading">Original invoice</h2>
      <div className="review-view-controls">
        {pageCount > 1 && <button type="button" className="review-page-arrow" aria-label="Previous page"
          disabled={page <= 1} onClick={() => onPageChange(page - 1)}>‹</button>}
        <span className="review-page-number" aria-label={`Page ${page} of ${pageCount}`}>{page} / {pageCount}</span>
        {pageCount > 1 && <button type="button" className="review-page-arrow" aria-label="Next page"
          disabled={page >= pageCount} onClick={() => onPageChange(page + 1)}>›</button>}
        <select aria-label="Zoom" value={zoom} onChange={event => setZoom(Number(event.currentTarget.value))}>
          <option value={100}>Fit width</option>
          <option value={150}>150%</option>
          <option value={200}>200%</option>
        </select>
      </div>
    </div>
    <p className="source-selection" role="status">
      {box && selected ? `${fieldLabel(selected.label, selected.custom?.printedLabel ?? selected.printedLabel)} highlighted on page ${page}.`
        : selected?.sourcePage === page - 1 ? `${fieldLabel(selected.label, selected.custom?.printedLabel ?? selected.printedLabel)} linked to page ${page}.` : ''}
    </p>
    {sourceError && <>
      <p className="error" role="alert">Unable to load the original invoice.</p>
      <button type="button" className="secondary" onClick={onRetry}>Retry preview</button>
    </>}
    {!sourceError && !file && <p role="status">Loading original invoice…</p>}
    {file && <div className="source-viewport" role="region" aria-label="Source page preview" tabIndex={0}>
      <div style={{ inlineSize: `${zoom}%` }}>
        {job.mediaType === 'application/pdf' ? <Suspense fallback={<p role="status">Loading PDF viewer…</p>}>
          <PdfSource file={file} page={page}>{highlight}</PdfSource>
        </Suspense> : <ImageSource file={file}>{highlight}</ImageSource>}
      </div>
    </div>}
  </section>;
}
