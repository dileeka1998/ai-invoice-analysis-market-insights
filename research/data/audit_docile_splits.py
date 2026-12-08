"""Audit provisional DocILE splits without opening reserved annotations."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
from itertools import combinations
import json
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile

from research.data.prepare_docile_pilot import ROOT, connected_groups

DOCILE = ROOT / '.local-data/docile'
MANIFESTS = {
    'released': 'released_train_ids',
    'reserved': 'reserved_validation_ids',
    'eligible': 'eligible_invoice_ids',
    'fitting': 'invoice_fit_ids',
    'tuning': 'invoice_tuning_ids',
    'pilot': 'pilot_ids',
}


def read_ids(payload: bytes, name: str) -> set[str]:
    ids = json.loads(payload)
    if not isinstance(ids, list) or not ids or not all(
        isinstance(doc, str) and re.fullmatch(r'[a-zA-Z0-9_-]+', doc) for doc in ids
    ):
        raise ValueError(f'{name} must contain a nonempty list of valid document IDs.')
    if len(set(ids)) != len(ids):
        raise ValueError(f'{name} contains duplicate IDs.')
    return set(ids)


def audit_splits(archive: Path, preparation: Path) -> dict:
    ids = {
        split: read_ids((preparation / 'manifests' / f'{name}.json').read_bytes(), name)
        for split, name in MANIFESTS.items()
    }
    released, reserved = ids['released'], ids['reserved']
    fitting, tuning = ids['fitting'], ids['tuning']
    if released & reserved or fitting & tuning:
        raise ValueError('Release or development splits overlap.')
    if fitting | tuning != ids['eligible'] or not ids['eligible'] <= released:
        raise ValueError('Fitting and tuning must partition the eligible released training IDs.')
    if not ids['pilot'] <= fitting:
        raise ValueError('Pilot IDs must all be in fitting.')

    splits = {
        'fitting': fitting, 'tuning': tuning, 'reserved': reserved,
        'other_training': released - ids['eligible'],
    }
    hashes = defaultdict(Counter)
    with ZipFile(archive) as dataset:
        for member, split in [('train.json', 'released'), ('val.json', 'reserved')]:
            if read_ids(dataset.read(member), member) != ids[split]:
                raise ValueError(f'{member} disagrees with the prepared manifest.')

        records = {
            doc: {'metadata': json.loads(dataset.read(f'annotations/{doc}.json'))['metadata']}
            for doc in sorted(ids['eligible'])
        }
        shared_layout_groups = sum(
            bool(fitting.intersection(group) and tuning.intersection(group))
            for group in connected_groups(records)
        )
        for split, documents in splits.items():
            for doc in sorted(documents):
                with dataset.open(f'pdfs/{doc}.pdf') as pdf:
                    digest = hashlib.file_digest(pdf, 'sha256').digest()
                hashes[digest][split] += 1

    duplicates = [counts for counts in hashes.values() if counts.total() > 1]
    within = Counter(split for group in duplicates for split, count in group.items() if count > 1)
    across = Counter(
        f'{first}:{second}'
        for group in duplicates for first, second in combinations(sorted(group), 2)
    )
    return {
        'manifest_documents': {split: len(documents) for split, documents in ids.items()},
        'fitting_tuning_shared_layout_or_source_groups': shared_layout_groups,
        'pdfs_checked_by_split': {split: len(documents) for split, documents in splits.items()},
        'byte_identical_pdf_groups': len(duplicates),
        'byte_identical_groups_within_split': dict(within),
        'byte_identical_groups_across_split_pairs': dict(across),
        'reserved_annotations_opened': 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, default=DOCILE / 'annotated-trainval.zip')
    parser.add_argument('--preparation', type=Path, default=DOCILE / 'preparation-v1')
    args = parser.parse_args()
    try:
        report = audit_splits(args.archive, args.preparation)
    except (BadZipFile, KeyError, OSError, ValueError) as error:
        parser.exit(1, f'Audit failed ({type(error).__name__}): {error}\n')
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
