import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import type { UploadJob } from '../../jobs/api/jobs';
import { getSourceCharacters } from '../api/review';
import type { ReviewField, SourceCharacter, SourceMark } from '../api/review';
import { fieldLabel } from '../../../shared/utils/field-label';

import { SourceMarkOverlay } from './SourceMarkOverlay';
import { TextMarkOverlay } from './TextMarkOverlay';
import { markedText, matchingCharacterRange, sourceBoxStyle } from '../utils/source-box';

const PdfSource = lazy(() => import('./PdfSource'));

const markInstructions = {
  area: 'Drag around the value, or use arrow keys to move the box and Shift + arrows to resize.',
  loading: 'Reading text on this page…',
  missed: 'No readable text at that spot. Try a nearby character or choose Area.',
  ready: 'Drag across the text to select it, or use Shift + Left or Right to extend a selection.',
  unavailable: 'No selectable text found here. Choose Area to mark it by hand.',
} as const;

function ImageSource({ file, children }: { file: Blob; children: ReactNode }) {
  const [url, setUrl] = useState<string>();
  const [error, setError] = useState(false);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const objectUrl = URL.createObjectURL(file);
    setUrl(objectUrl);
    return () => URL.revokeObjectURL(objectUrl);
  }, [file]);
  if (error) return <p role="alert">The original image could not be displayed.</p>;
  return url && <div className="review-page">
    <img alt="Original invoice image, page 1" src={url} onLoad={() => setReady(true)} onError={() => setError(true)} />
    {ready && children}
  </div>;
}

function SourceHighlight({ source, zoom, original }: { source: SourceMark; zoom: number; original: boolean }) {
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
  }, [source, zoom]);
  return <>
    <span ref={highlight} aria-hidden="true"
      className={`source-highlight${original || source.regions ? ' source-original-location' : ''}`}
      style={sourceBoxStyle(source.bbox)} />
    {!original && source.regions?.map((box, index) =>
      <span key={index} aria-hidden="true" className="source-highlight source-text-highlight" style={sourceBoxStyle(box)} />)}
  </>;
}

export function ReviewSource({ job, file, page, pageCount, selected, onPageChange, sourceError, onRetry, marking, readOnly }: {
  readOnly?: boolean;
  job: Pick<UploadJob, 'id'>;
  file?: Blob;
  page: number;
  pageCount: number;
  selected?: ReviewField;
  onPageChange: (page: number) => void;
  sourceError: boolean;
  onRetry: () => void;
  marking?: {
    label: string; field: ReviewField; candidate?: { mark: SourceMark; text?: string };
    mode: 'text' | 'area'; onModeChange: (mode: 'text' | 'area') => void;
    onChange: (mark: SourceMark, text?: string) => void;
    onApply: (mark: SourceMark, text?: string) => void;
    onCancel: () => void;
  };
}) {
  const [zoom, setZoom] = useState(100);
  const original = Boolean(selected && selected.originalValue !== null && selected.value !== selected.originalValue && !selected.manualSource);
  const source = selected?.manualSource ?? selected?.source;
  const sourceOnPage = source?.pageIndex === page - 1 ? source : undefined;
  const fieldSource = marking?.field.source;
  const region = fieldSource?.pageIndex === page - 1 ? fieldSource.bbox : undefined;
  const regionKey = region?.join(',') ?? '';
  const textKey = marking?.mode === 'text' ? `${job.id}:${page}:${regionKey}` : undefined;
  const [text, setText] = useState<{ key: string; characters: SourceCharacter[] }>();
  const [missedText, setMissedText] = useState(false);
  useEffect(() => { setMissedText(false); }, [marking?.field.id, marking?.mode, page]);
  const textCache = useRef(new Map<string, SourceCharacter[]>());
  useEffect(() => {
    if (!textKey) return;
    const cached = textCache.current.get(textKey);
    if (cached) {
      setText({ key: textKey, characters: cached });
      return;
    }
    const abort = new AbortController();
    const box = regionKey ? regionKey.split(',').map(Number) as SourceMark['bbox'] : undefined;
    async function load() {
      const cropped = await getSourceCharacters(job.id, page - 1, box, abort.signal);
      return box && !cropped.length ? getSourceCharacters(job.id, page - 1, undefined, abort.signal) : cropped;
    }
    load().then(characters => {
      if (!abort.signal.aborted) {
        if (textCache.current.size >= 8) textCache.current.clear();
        textCache.current.set(textKey, characters);
        setText({ key: textKey, characters });
      }
    }).catch(() => {
      if (!abort.signal.aborted) setText({ key: textKey, characters: [] });
    });
    return () => abort.abort();
  }, [job.id, page, regionKey, textKey]);

  const characters = text?.key === textKey ? text?.characters : undefined;
  const textCandidate = marking && !missedText && characters?.length
    ? (marking.candidate?.mark.regions ? marking.candidate : matchingCharacterRange(characters, marking.field.value, page - 1))
    : undefined;
  const selectedText = textCandidate && characters
    ? textCandidate.text ?? markedText(characters, textCandidate.mark) : undefined;
  const areaCandidate = marking?.candidate?.mark ?? (fieldSource?.pageIndex === page - 1 ? fieldSource : undefined);
  const candidate = marking?.mode === 'text' ? textCandidate?.mark : areaCandidate;
  const instruction = marking?.mode === 'area' ? 'area' : characters === undefined ? 'loading'
    : missedText ? 'missed' : characters.length ? 'ready' : 'unavailable';
  let highlight: ReactNode;
  if (!marking) {
    highlight = sourceOnPage && <SourceHighlight source={sourceOnPage} zoom={zoom} original={original} />;
  } else if (marking.mode === 'area') {
    highlight = <SourceMarkOverlay key={page} candidate={areaCandidate?.bbox}
      onChange={bbox => marking.onChange({ pageIndex: page - 1, bbox })}
      onApply={bbox => marking.onApply({ pageIndex: page - 1, bbox })} />;
  } else if (characters?.length) {
    highlight = <TextMarkOverlay key={textKey} characters={characters} candidate={textCandidate?.mark} pageIndex={page - 1}
      onChange={(mark, text) => { setMissedText(false); marking.onChange(mark, text); }}
      onApply={mark => marking.onApply(mark, selectedText)}
      onMiss={() => setMissedText(true)} />;
  }

  return <section className="review-source" aria-labelledby="review-source-heading" onKeyDown={event => {
    if (marking && event.key === 'Escape') {
      event.stopPropagation();
      marking.onCancel();
    }
  }}>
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
    {marking && <div className="source-mark-toolbar">
      <div className="source-mark-control-row">
        <strong>Mark {marking.label}</strong>
        <div className="source-mark-buttons source-mark-modes" role="group" aria-label="Mark mode">
          <button type="button" className="secondary" aria-pressed={marking.mode === 'text'}
            onClick={() => marking.onModeChange('text')}>Text</button>
          <button type="button" className="secondary" aria-pressed={marking.mode === 'area'}
            onClick={() => marking.onModeChange('area')}>Area</button>
        </div>
        <div className="source-mark-buttons">
          <button type="button" className="secondary" onClick={marking.onCancel}>Cancel</button>
          <button type="button" className="primary" disabled={!candidate}
            onClick={() => {
              if (!candidate) return;
              if (marking.mode === 'text') marking.onApply(candidate, selectedText);
              else marking.onApply({ pageIndex: candidate.pageIndex, bbox: candidate.bbox });
            }}>Use mark</button>
        </div>
      </div>
      <p id="source-mark-hint" className="source-mark-hint" role="status">
        {Object.entries(markInstructions).map(([state, message]) =>
          <span key={state} aria-hidden={state !== instruction}>{message}</span>)}
      </p>
      {marking.mode === 'text' && <p className="source-mark-text" aria-label="Selected text">
        {(selectedText?.length ?? 0) <= 1000 ? selectedText : 'Select up to 1,000 characters to fill the field.'}
      </p>}
    </div>}
    {!marking && <p className="source-selection" role="status">
      {sourceOnPage && selected ? original ? `Original OCR location on page ${page}. ` +
        (readOnly ? 'The reviewed value was corrected.' : 'Mark the corrected text to highlight it.')
        : `${fieldLabel(selected.label, selected.custom?.printedLabel ?? selected.printedLabel)} highlighted on page ${page}.`
        : selected?.sourcePage === page - 1 ? `${fieldLabel(selected.label, selected.custom?.printedLabel ?? selected.printedLabel)} linked to page ${page}.` : ''}
    </p>}
    {sourceError && <>
      <p className="error" role="alert">Unable to load the original invoice.</p>
      <button type="button" className="secondary" onClick={onRetry}>Retry preview</button>
    </>}
    {!sourceError && !file && <p role="status">Loading original invoice…</p>}
    {file && <div className="source-viewport" role="region" aria-label="Source page preview" tabIndex={0}>
      <div style={{ inlineSize: `${zoom}%` }}>
        {file.type === 'application/pdf' ? <Suspense fallback={<p role="status">Loading PDF viewer…</p>}>
          <PdfSource file={file} page={page}>{highlight}</PdfSource>
        </Suspense> : <ImageSource file={file}>{highlight}</ImageSource>}
      </div>
    </div>}
  </section>;
}
