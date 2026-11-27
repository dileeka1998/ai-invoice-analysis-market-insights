"""Profile training annotations, reserve validation IDs, and extract a private pilot.

Only Python's standard library is required. Validation annotation files are never read.
The split is provisional until the experiment protocol is reviewed and frozen.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
SEED = 20261109


def stable_key(value: str) -> str:
    return hashlib.sha256(f"{SEED}:{value}".encode()).hexdigest()


def connected_groups(records: dict) -> list[list[str]]:
    """Keep matching layout IDs or source/original-file IDs in the same group."""
    parents = {key: key for key in records}

    def find(key):
        while parents[key] != key:
            parents[key] = parents[parents[key]]
            key = parents[key]
        return key

    def union(a, b):
        a, b = find(a), find(b)
        if a != b:
            parents[max(a, b)] = min(a, b)

    seen = {}
    for docid, item in sorted(records.items()):
        meta = item['metadata']
        keys = []
        if meta.get('cluster_id') is not None:
            keys.append(('layout', str(meta['cluster_id'])))
        if meta.get('original_filename'):
            keys.append(('source_file', meta.get('source'), meta['original_filename']))
        for key in keys:
            if key in seen:
                union(docid, seen[key])
            else:
                seen[key] = docid
    groups = defaultdict(list)
    for docid in sorted(records):
        groups[find(docid)].append(docid)
    return sorted(groups.values(), key=lambda group: stable_key('|'.join(group)))


def split_records(records: dict, fraction: float = 0.15) -> tuple[list[str], list[str]]:
    groups = connected_groups(records)
    if len(groups) < 2:
        raise ValueError('Need at least two independent groups for a training/development split.')
    target = max(1, round(len(records) * fraction))
    dev, train = [], []
    for group in groups[:-1]:
        (dev if len(dev) < target else train).extend(group)
    train.extend(groups[-1])
    return sorted(train), sorted(dev)


def select_pilot(records: dict, training: list[str], count: int = 12) -> list[str]:
    candidates = [doc for doc in training if records[doc]['line_item_extractions']]
    candidates.sort(key=stable_key)
    selected, seen_groups = [], set()
    group_by_doc = {doc: index for index, group in enumerate(connected_groups(records)) for doc in group}
    # Ensure the pilot covers each available page count before filling remaining slots.
    available_pages = sorted({records[doc]['metadata']['page_count'] for doc in candidates})
    for pages in available_pages:
        for doc in candidates:
            group = group_by_doc[doc]
            if records[doc]['metadata']['page_count'] == pages and group not in seen_groups:
                selected.append(doc)
                seen_groups.add(group)
                break
        if len(selected) >= count:
            return selected[:count]
    for doc in candidates:
        group = group_by_doc[doc]
        if doc not in selected and group not in seen_groups:
            selected.append(doc)
            seen_groups.add(group)
        if len(selected) >= count:
            break
    return selected


def write_json(path: Path, content) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def prepare(archive: Path, output: Path) -> dict:
    output = output.resolve()
    # This tool may only write within the repository's ignored data tree.
    private_root = (ROOT / '.local-data').resolve()
    output.relative_to(private_root)
    if output == private_root:
        raise ValueError('Output must be a strict descendant of the private .local-data directory.')
    if output.exists():
        raise ValueError('Output directory already exists. Review existing manifests instead of silently replacing them.')
    with ZipFile(archive) as z:
        names = set(z.namelist())
        training_ids = json.loads(z.read('train.json'))
        validation_ids = json.loads(z.read('val.json'))
        training_set, validation_set = set(training_ids), set(validation_ids)
        if len(training_set) != len(training_ids) or len(validation_set) != len(validation_ids):
            raise ValueError('Duplicate IDs within a release split.')
        if training_set & validation_set:
            raise ValueError('Training and reserved validation IDs overlap.')
        if not all(re.fullmatch(r'[a-zA-Z0-9_-]+', doc) for doc in training_ids + validation_ids):
            raise ValueError('Unexpected document identifier format.')

        def read_training_annotation(docid):
            if docid not in training_set or docid in validation_set:
                raise ValueError('Attempt to read an annotation outside the released training split.')
            return json.loads(z.read(f'annotations/{docid}.json'))

        types, languages, all_pages = Counter(), Counter(), Counter()
        eligible = {}
        for docid in training_ids:
            annotation = read_training_annotation(docid)
            meta = annotation['metadata']
            types[meta['document_type']] += 1
            languages[meta['language']] += 1
            all_pages[meta['page_count']] += 1
            if meta['document_type'] == 'tax_invoice' and meta['language'] == 'eng':
                eligible[docid] = annotation
        fit, tune = split_records(eligible)
        pilot = select_pilot(eligible, fit)
        if len(pilot) < 3:
            raise ValueError('Insufficient independent pilot examples.')
        assert set(fit).isdisjoint(tune)
        assert set(pilot).issubset(fit)
        assert not (set(fit + tune) & validation_set)
        for group in connected_groups(eligible):
            assert not (set(group) & set(fit) and set(group) & set(tune))

        headers, li_types, pages = Counter(), Counter(), Counter()
        for annotation in eligible.values():
            headers.update({field['fieldtype'] for field in annotation['field_extractions']})
            li_types.update({field['fieldtype'] for field in annotation['line_item_extractions']})
            pages[annotation['metadata']['page_count']] += 1
        line_item_eligible = sorted(doc for doc, annotation in eligible.items() if annotation['line_item_extractions'])
        digest = hashlib.sha256()
        with archive.open('rb') as stream:
            for chunk in iter(lambda: stream.read(8 * 1024 ** 2), b''):
                digest.update(chunk)
        report = {
            'seed': SEED,
            'protocol_status': 'provisional; not frozen for final evaluation',
            'archive_sha256': digest.hexdigest(),
            'released_training_documents': len(training_ids),
            'reserved_validation_document_ids': len(validation_ids),
            'validation_annotation_files_read': 0,
            'training_document_types': dict(types),
            'training_languages': dict(languages),
            'training_page_counts': dict(sorted(all_pages.items())),
            'eligibility': {'document_type': 'tax_invoice', 'language': 'eng'},
            'eligible_invoices': len(eligible),
            'eligible_invoices_with_line_item_annotations': len(line_item_eligible),
            'eligible_invoice_page_counts': dict(sorted(pages.items())),
            'eligible_invoice_header_document_coverage': dict(headers),
            'eligible_invoice_line_item_document_coverage': dict(li_types),
            'fit_documents': len(fit),
            'tuning_documents': len(tune),
            'pilot_documents': len(pilot),
            'pilot_page_counts': dict(Counter(eligible[doc]['metadata']['page_count'] for doc in pilot)),
            'split_grouping': 'connected components of layout ID and (source, original filename)',
            'target_tuning_fraction': 0.15,
            'final_validation_invoice_eligibility': 'deferred until criteria are frozen; 500 IDs reserved, not 500 confirmed invoices',
            'pending_checks': ['PDF-content duplicate audit', 'cross-release metadata/layout and duplicate audit before final scoring', 'visual pilot review', 'final target labels and primary workload freeze'],
        }
        manifests = {
            'released_train_ids': training_ids,
            'reserved_validation_ids': validation_ids,
            'eligible_invoice_ids': sorted(eligible),
            'invoice_fit_ids': fit,
            'invoice_tuning_ids': tune,
            'annotated_line_item_invoice_ids': line_item_eligible,
            'pilot_ids': pilot,
        }
        resources = []
        for docid in pilot:
            assert docid in training_set and docid not in validation_set
            for folder, suffix in [('annotations', '.json'), ('ocr', '.json'), ('pdfs', '.pdf')]:
                member = f'{folder}/{docid}{suffix}'
                if member not in names:
                    raise ValueError(f'Missing pilot {folder} resource.')
                resources.append(member)

        # Build beside the final directory so a failed read/write cannot publish
        # incomplete manifests. TemporaryDirectory owns only this run's files.
        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=f'.{output.name}-', dir=output.parent) as temporary:
            staged_output = Path(temporary) / 'prepared'
            for name, ids in manifests.items():
                write_json(staged_output / 'manifests' / f'{name}.json', ids)
            write_json(staged_output / 'training_profile.json', report)
            for member in resources:
                target = staged_output / 'pilot' / member
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(member))
            write_json(staged_output / 'pilot' / 'train.json', pilot)
            if output.exists():
                raise ValueError('Output directory already exists. Review existing manifests instead of silently replacing them.')
            staged_output.rename(output)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, default=ROOT / '.local-data/docile/annotated-trainval.zip')
    parser.add_argument('--output', type=Path, default=ROOT / '.local-data/docile/preparation-v1')
    args = parser.parse_args()
    try:
        report = prepare(args.archive, args.output)
    except (ValueError, KeyError, OSError) as error:
        parser.exit(1, f'Preparation failed: {error}\n')
    print(json.dumps({key: report[key] for key in [
        'released_training_documents', 'reserved_validation_document_ids', 'validation_annotation_files_read',
        'eligible_invoices', 'eligible_invoices_with_line_item_annotations', 'fit_documents',
        'tuning_documents', 'pilot_documents', 'pilot_page_counts']}, indent=2))
    print(f'Private manifests, profile and pilot files: {args.output.resolve()}')
    print('Splits are provisional. No training or evaluation has been run.')


if __name__ == '__main__':
    main()
