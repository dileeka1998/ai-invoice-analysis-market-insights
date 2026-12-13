import type { SourceCharacter, SourceMark } from '../api/review';

type Box = SourceMark['bbox'];

function enclosing(first: Box, second: Box): Box {
  return [Math.min(first[0], second[0]), Math.min(first[1], second[1]),
    Math.max(first[2], second[2]), Math.max(first[3], second[3])];
}

export function characterRange(characters: SourceCharacter[], anchor: number, end: number, pageIndex: number): SourceMark {
  const lines = new Map<number, Box>();
  for (const character of characters.slice(Math.min(anchor, end), Math.max(anchor, end) + 1)) {
    const line = lines.get(character.line);
    lines.set(character.line, line ? enclosing(line, character.bbox) : character.bbox);
  }
  const regions = [...lines.values()];
  return { pageIndex, bbox: regions.reduce(enclosing), regions };
}

export function characterAt(characters: SourceCharacter[], x: number, y: number) {
  let index: number | undefined;
  let closest = Infinity;
  characters.forEach(({ bbox: [left, top, right, bottom] }, position) => {
    const dx = Math.max(left - x, x - right, 0);
    const dy = Math.max(top - y, y - bottom, 0);
    const distance = dx ** 2 + 4 * dy ** 2;
    if (dx <= Math.max(.008, (right - left) * 1.5) && dy <= Math.max(.003, (bottom - top) * .6)
        && distance < closest) {
      index = position;
      closest = distance;
    }
  });
  return index;
}

export function matchingCharacterRange(characters: SourceCharacter[], value: string, pageIndex: number) {
  const search = value.replace(/\s+/g, '').toLowerCase();
  if (!search || characters.some(character => character.text.toLowerCase().length !== 1)) return;
  const text = characters.map(character => character.text.toLowerCase()).join('');
  const first = text.indexOf(search);
  if (first < 0 || text.indexOf(search, first + 1) >= 0) return;
  return characterRange(characters, first, first + search.length - 1, pageIndex);
}

export function sourceBoxStyle([left, top, right, bottom]: SourceMark['bbox']) {
  return {
    left: `${left * 100}%`, top: `${top * 100}%`,
    width: `${(right - left) * 100}%`, height: `${(bottom - top) * 100}%`,
  };
}
