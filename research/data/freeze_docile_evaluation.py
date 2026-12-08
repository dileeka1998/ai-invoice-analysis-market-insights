"""Build the private DocILE evaluation manifest from metadata and PDF/OCR fingerprints."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
from itertools import combinations
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unicodedata
from zipfile import BadZipFile, ZipFile

from research.data.audit_docile_splits import DOCILE, MANIFESTS, audit_splits, read_ids
from research.data.prepare_docile_pilot import ROOT, connected_groups, write_json

POLICY = 'docile-evaluation-v1'
DPI = 72
MAX_PAGE_DISTANCE = 4
MIN_OCR_CHARACTERS = 50


@dataclass(frozen=True)
class Fingerprint:
    rendered_sha256: str
    page_hashes: tuple[int, ...]
    ocr_sha256: str | None


def image_hash(image) -> int:
    from PIL import Image

    digest = 0
    horizontal = image.resize((9, 8), Image.Resampling.LANCZOS)
    vertical = image.resize((8, 9), Image.Resampling.LANCZOS)
    for y in range(8):
        for x in range(8):
            digest = (digest << 1) | (horizontal.getpixel((x, y)) > horizontal.getpixel((x + 1, y)))
            digest = (digest << 1) | (vertical.getpixel((x, y)) > vertical.getpixel((x, y + 1)))
    return digest


def fingerprint_pdf(pdf: bytes, ocr_payload: bytes, expected_pages: int) -> Fingerprint:
    import pymupdf
    from PIL import Image

    ocr_pages = json.loads(ocr_payload)['pages']
    rendered = hashlib.sha256()
    page_hashes, normalized_pages = [], []
    with pymupdf.open(stream=pdf, filetype='pdf') as document:
        if len(document) != expected_pages or len(ocr_pages) != expected_pages:
            raise ValueError('PDF, OCR and metadata page counts disagree.')
        for index, (page, ocr_page) in enumerate(zip(document, ocr_pages)):
            if ocr_page['page_idx'] != index:
                raise ValueError('OCR pages must appear in consecutive zero-based order.')
            pixels = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY, alpha=False, annots=False)
            rendered.update(f'{pixels.width}x{pixels.height}\n'.encode())
            samples = pixels.samples
            rendered.update(samples)
            page_hashes.append(image_hash(Image.frombytes('L', (pixels.width, pixels.height), samples)))
            text = ' '.join(
                word['value'] for block in ocr_page['blocks'] for line in block['lines']
                for word in line['words']
            )
            text = unicodedata.normalize('NFKC', text).casefold()
            normalized_pages.append(''.join(character for character in text if character.isalnum()))
    transcript = '\n'.join(normalized_pages)
    ocr_sha256 = None
    if sum(map(len, normalized_pages)) >= MIN_OCR_CHARACTERS:
        ocr_sha256 = hashlib.sha256(transcript.encode()).hexdigest()
    return Fingerprint(rendered.hexdigest(), tuple(page_hashes), ocr_sha256)


def duplicate_pairs(fingerprints: dict[str, Fingerprint]) -> dict[tuple[str, str], str]:
    exact, ocr_matches = defaultdict(list), defaultdict(list)
    for doc, fingerprint in sorted(fingerprints.items()):
        exact[fingerprint.rendered_sha256].append(doc)
        if fingerprint.ocr_sha256 is not None:
            ocr_matches[(len(fingerprint.page_hashes), fingerprint.ocr_sha256)].append(doc)

    pairs = {
        pair: 'rendered_identical'
        for documents in exact.values() for pair in combinations(documents, 2)
    }
    for documents in ocr_matches.values():
        for first, second in combinations(documents, 2):
            if all(
                (left ^ right).bit_count() <= MAX_PAGE_DISTANCE
                for left, right in zip(fingerprints[first].page_hashes, fingerprints[second].page_hashes)
            ):
                pairs.setdefault((first, second), 'perceptual_and_ocr_match')
    return pairs


def evaluation_sets(fitting, tuning, reserved, metadata, pairs):
    used = fitting | tuning
    eligible = {
        doc for doc in reserved
        if metadata[doc]['document_type'] == 'tax_invoice' and metadata[doc]['language'] == 'eng'
    }
    familiar = set()
    for group in connected_groups({doc: {'metadata': item} for doc, item in metadata.items()}):
        if used.intersection(group):
            familiar.update(eligible.intersection(group))

    # Quarantine both ends of a reserved/reserved match so no flagged duplicate enters scoring.
    duplicate_reserved = eligible.intersection(doc for pair in pairs for doc in pair)
    unknown_layout = {doc for doc in eligible if metadata[doc].get('cluster_id') is None}
    primary = eligible - familiar - duplicate_reserved - unknown_layout
    secondary = (eligible & familiar) - duplicate_reserved - unknown_layout
    return {
        'eligible_reserved_ids': sorted(eligible),
        'primary_unseen_layout_ids': sorted(primary),
        'secondary_familiar_layout_ids': sorted(secondary),
        'duplicate_reserved_ids': sorted(duplicate_reserved),
        'unknown_layout_reserved_ids': sorted(unknown_layout),
    }


def read_metadata(dataset, documents):
    # DocILE stores document metadata alongside its field labels. Project only the split-policy keys.
    metadata = {}
    for doc in sorted(documents):
        source = json.loads(dataset.read(f'annotations/{doc}.json'))['metadata']
        metadata[doc] = {
            key: source.get(key) for key in
            ('cluster_id', 'source', 'original_filename', 'document_type', 'language', 'page_count')
        }
    return metadata


def build(archive: Path, preparation: Path):
    initial = audit_splits(archive, preparation)
    ids = {
        split: read_ids((preparation / 'manifests' / f'{MANIFESTS[split]}.json').read_bytes(), split)
        for split in ('fitting', 'tuning', 'reserved', 'pilot')
    }
    fitting, tuning, reserved = ids['fitting'], ids['tuning'], ids['reserved']
    with ZipFile(archive) as dataset:
        metadata = read_metadata(dataset, fitting | tuning | reserved)
        for doc in fitting | tuning:
            if metadata[doc].get('cluster_id') is None:
                raise ValueError('A fitting or tuning document has no layout ID.')
        if any(not metadata[doc][key] for doc in reserved for key in ('document_type', 'language')):
            raise ValueError('A reserved document is missing eligibility metadata.')
        eligible_reserved = set(evaluation_sets(fitting, tuning, reserved, metadata, {})['eligible_reserved_ids'])
        documents = sorted(fitting | tuning | eligible_reserved)
        fingerprints = {}
        for index, doc in enumerate(documents, start=1):
            fingerprints[doc] = fingerprint_pdf(
                dataset.read(f'pdfs/{doc}.pdf'), dataset.read(f'ocr/{doc}.json'), metadata[doc]['page_count'],
            )
            if index % 1000 == 0 or index == len(documents):
                print(f'Screened {index}/{len(documents)} PDFs.', file=sys.stderr, flush=True)

    pairs = duplicate_pairs(fingerprints)
    groups = {doc: split for split in ('fitting', 'tuning', 'reserved') for doc in ids[split]}
    pair_counts = Counter(
        ':'.join(sorted({groups[first], groups[second]}))
        for first, second in pairs
    )
    manifests = evaluation_sets(fitting, tuning, reserved, metadata, pairs)
    status = 'frozen'
    if (
        initial['fitting_tuning_shared_layout_or_source_groups']
        or initial['byte_identical_groups_across_split_pairs']
        or pair_counts['fitting:tuning']
        or not manifests['primary_unseen_layout_ids']
    ):
        status = 'review_required'
    with archive.open('rb') as stream:
        archive_sha256 = hashlib.file_digest(stream, 'sha256').hexdigest()
    report = {
        'policy': POLICY, 'status': status, 'archive_sha256': archive_sha256,
        'release_pdf_audit': initial,
        'reserved_annotation_containers_read_for_metadata': len(reserved),
        'render_dpi': DPI, 'max_perceptual_hamming_distance_per_page': MAX_PAGE_DISTANCE,
        'min_normalized_ocr_characters': MIN_OCR_CHARACTERS,
        'pdfs_screened': len(fingerprints),
        'visual_duplicate_pair_counts': dict(pair_counts),
        'duplicate_pair_types': dict(Counter(pairs.values())),
        'manifest_counts': {name: len(documents) for name, documents in manifests.items()},
        'development_manifest_sha256': {
            split: hashlib.sha256('\n'.join(sorted(ids[split])).encode()).hexdigest()
            for split in ids
        },
    }
    return report, manifests, pairs


def publish(output, report, manifests, pairs):
    output = output.resolve()
    private_root = (ROOT / '.local-data').resolve()
    output.relative_to(private_root)
    if output == private_root or output.exists():
        raise ValueError('Use a new output directory below .local-data.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        staged = Path(temporary) / 'evaluation'
        write_json(staged / 'audit.json', report)
        write_json(staged / 'duplicate_pairs.json', [
            {'first': first, 'second': second, 'reason': reason}
            for (first, second), reason in sorted(pairs.items())
        ])
        if report['status'] == 'frozen':
            for name, documents in manifests.items():
                write_json(staged / 'manifests' / f'{name}.json', documents)
        staged.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, default=DOCILE / 'annotated-trainval.zip')
    parser.add_argument('--preparation', type=Path, default=DOCILE / 'preparation-v1')
    parser.add_argument('--output', type=Path, default=DOCILE / 'evaluation-v1')
    args = parser.parse_args()
    try:
        report, manifests, pairs = build(args.archive, args.preparation)
        publish(args.output, report, manifests, pairs)
    except (BadZipFile, ImportError, KeyError, OSError, ValueError) as error:
        parser.exit(1, f'Evaluation audit failed ({type(error).__name__}): {error}\n')
    print(json.dumps(report, indent=2, sort_keys=True))
    if report['status'] != 'frozen':
        parser.exit(1, 'Review the private audit before freezing the evaluation manifests.\n')


if __name__ == '__main__':
    main()
