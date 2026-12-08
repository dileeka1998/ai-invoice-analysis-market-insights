"""Load cached DocILE OCR for both extraction methods, in stored reading order."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re

from research.data.prepare_docile_pilot import ROOT

PREPARATION = ROOT / '.local-data/docile/preparation-v1'
OCR_ENGINE = 'DocILE cached docTR'
OCR_REVISION = 'shared-ocr-v1-original-geometry'
Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class Word:
    text: str
    bbox: Box
    line_index: int = 0

    @property
    def layoutlm_box(self) -> list[int]:
        return [int(coordinate * 1000) for coordinate in self.bbox]


@dataclass(frozen=True)
class SharedOCR:
    pages: tuple[tuple[Word, ...], ...]
    input_sha256: str


def covering_box(boxes: list[Box]) -> Box:
    left, top, right, bottom = zip(*boxes)
    return min(left), min(top), max(right), max(bottom)


def read_bbox(coordinates) -> Box:
    left, top, right, bottom = coordinates
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
        raise ValueError('Expected a nonempty relative box within the page.')
    return float(left), float(top), float(right), float(bottom)


def load_ocr(path: Path) -> SharedOCR:
    return decode_ocr(path.read_bytes())


def decode_ocr(payload: bytes) -> SharedOCR:
    pages = []
    for index, page in enumerate(json.loads(payload)['pages']):
        if page['page_idx'] != index:
            raise ValueError('OCR pages must appear in consecutive zero-based order.')
        words = []
        lines = (line for block in page['blocks'] for line in block['lines'])
        for line_index, line in enumerate(lines):
            for word in line['words']:
                text = word['value']
                if not isinstance(text, str):
                    raise ValueError('Expected OCR word text.')
                if not text.strip():
                    continue
                (left, top), (right, bottom) = word['geometry']
                words.append(Word(text, read_bbox((left, top, right, bottom)), line_index))
        pages.append(tuple(words))
    if not pages:
        raise ValueError('OCR must contain at least one page.')
    return SharedOCR(tuple(pages), hashlib.sha256(payload).hexdigest())


def fitting_pilot_ids(preparation: Path) -> list[str]:
    def load_ids(name: str) -> list[str]:
        ids = json.loads((preparation / 'manifests' / f'{name}.json').read_bytes())
        if not isinstance(ids, list) or not all(
            isinstance(doc, str) and re.fullmatch(r'[a-zA-Z0-9_-]+', doc) for doc in ids
        ) or len(set(ids)) != len(ids):
            raise ValueError(f'Invalid or duplicate document ID in {name}.')
        return ids

    pilot = load_ids('pilot_ids')
    fitting = set(load_ids('invoice_fit_ids'))
    training = set(load_ids('released_train_ids'))
    excluded = set(load_ids('invoice_tuning_ids')) | set(load_ids('reserved_validation_ids'))
    if not pilot or not set(pilot) <= (fitting & training) - excluded:
        raise ValueError('Pilot must be a nonempty subset of fitting-only released training IDs.')
    return pilot
