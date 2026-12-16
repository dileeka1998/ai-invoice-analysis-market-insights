import { useEffect, useRef } from 'react';
import type { KeyboardEvent, PointerEvent } from 'react';
import type { SourceCharacter, SourceMark } from '../api/review';
import { characterAt, characterRange, sourceBoxStyle } from '../utils/source-box';

export function TextMarkOverlay({ characters, candidate, pageIndex, onChange, onApply, onMiss }: {
  characters: SourceCharacter[];
  candidate?: SourceMark;
  pageIndex: number;
  onChange: (mark: SourceMark, text: string) => void;
  onApply: (mark: SourceMark) => void;
  onMiss: () => void;
}) {
  const overlay = useRef<HTMLDivElement>(null);
  const range = useRef<{ anchor: number; end: number }>({ anchor: 0, end: 0 });
  const pointer = useRef<number>(undefined);
  useEffect(() => { overlay.current?.focus({ preventScroll: true }); }, []);

  function indexAt(event: PointerEvent<HTMLDivElement>) {
    const bounds = event.currentTarget.getBoundingClientRect();
    return characterAt(characters, (event.clientX - bounds.left) / bounds.width, (event.clientY - bounds.top) / bounds.height);
  }

  function select(anchor: number, end: number) {
    range.current = { anchor, end };
    const { mark, text } = characterRange(characters, anchor, end, pageIndex);
    onChange(mark, text);
  }

  function keyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === 'Enter' && candidate) {
      event.preventDefault();
      onApply(candidate);
    }
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    event.preventDefault();
    const end = Math.max(0, Math.min(characters.length - 1, range.current.end + (event.key === 'ArrowRight' ? 1 : -1)));
    select(event.shiftKey ? range.current.anchor : end, end);
  }

  return <div ref={overlay} tabIndex={0} className="source-mark-overlay source-text-overlay"
    role="group" aria-label="Select invoice text" aria-describedby="source-mark-hint"
    onKeyDown={keyDown} onPointerDown={event => {
      if (!event.isPrimary || event.button !== 0) return;
      event.preventDefault();
      event.currentTarget.focus({ preventScroll: true });
      const index = indexAt(event);
      if (index === undefined) {
        onMiss();
        return;
      }
      event.currentTarget.setPointerCapture(event.pointerId);
      pointer.current = event.pointerId;
      select(index, index);
    }} onPointerMove={event => {
      if (pointer.current !== event.pointerId) return;
      const index = indexAt(event);
      if (index !== undefined) select(range.current.anchor, index);
    }} onPointerUp={event => {
      if (pointer.current === event.pointerId) {
        const index = indexAt(event);
        if (index !== undefined) select(range.current.anchor, index);
      }
      pointer.current = undefined;
    }} onLostPointerCapture={() => { pointer.current = undefined; }}>
    {candidate?.regions?.map((box, index) =>
      <span key={index} aria-hidden="true" className="source-highlight source-text-preview" style={sourceBoxStyle(box)} />)}
  </div>;
}
