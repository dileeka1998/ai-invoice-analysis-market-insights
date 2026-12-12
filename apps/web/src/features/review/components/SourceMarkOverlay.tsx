import { useEffect, useRef, useState } from 'react';
import type { KeyboardEvent, PointerEvent } from 'react';
import type { SourceMark } from '../api/review';
import { sourceBoxStyle } from '../utils/source-box';

type Box = SourceMark['bbox'];
type Point = [number, number];
const minSize = .005;

function clamp(value: number, min = 0, max = 1) {
  return Math.min(max, Math.max(min, value));
}

function point(event: PointerEvent<HTMLDivElement>): Point {
  const bounds = event.currentTarget.getBoundingClientRect();
  return [clamp((event.clientX - bounds.left) / bounds.width), clamp((event.clientY - bounds.top) / bounds.height)];
}

function between([x, y]: Point, [endX, endY]: Point): Box {
  return [Math.min(x, endX), Math.min(y, endY), Math.max(x, endX), Math.max(y, endY)];
}

export function SourceMarkOverlay({ candidate, onChange, onApply }: {
  candidate?: Box;
  onChange: (box: Box) => void;
  onApply: (box: Box) => void;
}) {
  const overlay = useRef<HTMLDivElement>(null);
  const drag = useRef<{ start: Point; pointer: number }>(null);
  const [preview, setPreview] = useState<Box>();
  useEffect(() => { overlay.current?.focus({ preventScroll: true }); }, []);

  function start(event: PointerEvent<HTMLDivElement>) {
    if (!event.isPrimary || event.button !== 0) return;
    event.preventDefault();
    event.currentTarget.focus({ preventScroll: true });
    event.currentTarget.setPointerCapture(event.pointerId);
    const startPoint = point(event);
    drag.current = { start: startPoint, pointer: event.pointerId };
    setPreview(between(startPoint, startPoint));
  }

  function finish(event: PointerEvent<HTMLDivElement>) {
    if (drag.current?.pointer !== event.pointerId) return;
    const box = between(drag.current.start, point(event));
    drag.current = null;
    setPreview(undefined);
    if (box[2] - box[0] >= minSize && box[3] - box[1] >= minSize) onChange(box);
  }

  function keyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === 'Enter') {
      event.preventDefault();
      if (candidate) onApply(candidate);
      return;
    }
    const dx = Number(event.key === 'ArrowRight') - Number(event.key === 'ArrowLeft');
    const dy = Number(event.key === 'ArrowDown') - Number(event.key === 'ArrowUp');
    if (!dx && !dy) return;
    event.preventDefault();
    const [left, top, right, bottom] = candidate ?? [.4, .4, .6, .45];
    const step = event.altKey ? .002 : .01;
    if (event.shiftKey) {
      onChange([left, top, clamp(right + dx * step, left + minSize), clamp(bottom + dy * step, top + minSize)]);
    } else {
      const horizontal = clamp(dx * step, -left, 1 - right);
      const vertical = clamp(dy * step, -top, 1 - bottom);
      onChange([left + horizontal, top + vertical, right + horizontal, bottom + vertical]);
    }
  }

  const box = preview ?? candidate;
  return <div ref={overlay} className="source-mark-overlay" role="group" tabIndex={0}
    aria-label="Draw or adjust source mark" aria-describedby="source-mark-hint"
    onPointerDown={start} onPointerUp={finish} onLostPointerCapture={() => {
      drag.current = null;
      setPreview(undefined);
    }} onPointerMove={event => {
      if (drag.current?.pointer === event.pointerId) setPreview(between(drag.current.start, point(event)));
    }} onKeyDown={keyDown}>
    {box && <span className="source-highlight source-mark-preview" style={sourceBoxStyle(box)} aria-hidden="true" />}
  </div>;
}
