import type { SourceMark } from '../api/review';

export function sourceBoxStyle([left, top, right, bottom]: SourceMark['bbox']) {
  return {
    left: `${left * 100}%`, top: `${top * 100}%`,
    width: `${(right - left) * 100}%`, height: `${(bottom - top) * 100}%`,
  };
}
