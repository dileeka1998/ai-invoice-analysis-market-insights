"""Describe frozen EVAL-02 errors using saved matchings and cached OCR."""
import argparse
from collections import Counter, defaultdict
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from docile.dataset import CachingConfig, Dataset
from docile.evaluation.pcc import get_document_pccs
from docile.evaluation.pcc_field_matching import FieldMatching, get_matches

from research.data.invoice_labels import AMOUNT, DESCRIPTION, PRICE
from research.data.prepare_docile_pilot import write_json
from research.data.shared_ocr import decode_ocr
from research.evaluation.freeze_experiment import FINAL_SPLITS, verify
from research.evaluation.run_eval02 import METHODS, RUN_ROOT
from research.evaluation.score_development import LABELS, normalize_text
from research.evaluation.score_eval02 import check_run, read_json
from research.model.train_invoice_model import ARCHIVE, sha256_file


def word_indices(words, box):
    indices = []
    for index, word in enumerate(words):
        left, top, right, bottom = word.bbox
        width = max(0, min(right, box.right) - max(left, box.left))
        height = max(0, min(bottom, box.bottom) - max(top, box.top))
        if width * height >= 0.5 * (right - left) * (bottom - top):
            indices.append(index)
    return indices


def boundary_group(field, pages, owners):
    indices = word_indices(pages[field.page], field.bbox)
    if not indices:
        return 'no_aligned_words', False
    crossed = len({owners[field.page][index] for index in indices}) > 1
    discontinuous = indices[-1] - indices[0] + 1 != len(indices)
    return ('cross_owner' if crossed else 'single_owner'), discontinuous


def duplicate_stats(matching, footprint):
    groups = defaultdict(list)
    repeats = defaultdict(set)
    monetary = defaultdict(set)
    for pred, gold in matching.ordered_predictions_with_match:
        covered = footprint(pred)
        if covered:
            location = (pred.page, covered)
            groups[(pred.fieldtype, location)].append(gold is None)
            if pred.fieldtype in (AMOUNT, PRICE):
                monetary[location].add(pred.fieldtype)
        else:
            location = (pred.page, pred.bbox.to_tuple())
        if pred.fieldtype == DESCRIPTION and normalize_text(DESCRIPTION, pred.text):
            repeats[normalize_text(DESCRIPTION, pred.text)].add(location)
    return {
        'duplicate_footprint_groups': sum(len(group) > 1 for group in groups.values()),
        'excess_unmatched_same_label_footprint': sum(min(len(group) - 1, sum(group)) for group in groups.values()),
        'repeated_description_text_at_distinct_locations': sum(len(locations) > 1 for locations in repeats.values()),
        'price_and_amount_on_same_footprint': sum(len(labels) == 2 for labels in monetary.values()),
    }


def miss_categories(matching, row_free, footprint):
    by_type = defaultdict(list)
    for pred in matching.predictions:
        by_type[pred.page, pred.fieldtype].append(footprint(pred))
    recovered = Counter(pair.gold for pair in row_free.matches) - Counter(pair.gold for pair in matching.matches)
    misses, fragments = defaultdict(Counter), Counter()
    for gold in matching.false_negatives:
        covered = footprint(gold)
        same_type = by_type[gold.page, gold.fieldtype]
        if recovered[gold]:
            misses[gold.fieldtype]['localized_without_row_constraint'] += 1
            recovered[gold] -= 1
        elif not covered:
            misses[gold.fieldtype]['without_gold_pccs'] += 1
        elif any(covered & candidate for candidate in same_type):
            misses[gold.fieldtype]['same_label_overlap_without_match'] += 1
        else:
            misses[gold.fieldtype]['no_same_label_pcc_overlap'] += 1
        if gold.fieldtype == DESCRIPTION and covered:
            inside = {candidate for candidate in same_type if candidate and candidate < covered}
            if len(inside) >= 2:
                fragments['misses_with_multiple_distinct_inner_fragments'] += 1
                if frozenset.union(*inside) == covered:
                    fragments['inner_fragments_cover_gold_pccs'] += 1
    return misses, fragments


def measure_lir(matching, annotations, pcc, descriptions):
    if Counter(matching.annotations) != Counter(annotations):
        raise ValueError('Saved LIR matching and frozen annotations differ.')
    covered = {}

    def footprint(field):
        location = (field.page, field.bbox.to_tuple())
        if location not in covered:
            covered[location] = frozenset(pcc.get_covered_pccs(field.bbox, field.page))
        return covered[location]

    row_free = get_matches(matching.predictions, annotations, pcc, iou_threshold=1.0)
    misses, fragments = miss_categories(matching, row_free, footprint)
    duplicates = duplicate_stats(matching, footprint)
    matched = Counter(pair.gold for pair in matching.matches)
    boundary = defaultdict(Counter)
    for gold, group, discontinuous in descriptions:
        counts = boundary[group]
        counts['gold'] += 1
        counts['ocr_nonconsecutive'] += discontinuous
        if matched[gold]:
            counts['row_aware_matches'] += 1
            matched[gold] -= 1
    diagnostic = {
        'row_aware_matches': len(matching.matches),
        'row_agnostic_matches': len(row_free.matches),
        'documents_with_more_matches_without_row_constraint': len(row_free.matches) > len(matching.matches),
        'documents_with_zero_lir_predictions': not matching.predictions,
    }
    return diagnostic, misses, fragments, duplicates, boundary


def analyze_split(directory, split, ids, ownership, archive):
    reports, matches = {}, {}
    for method in METHODS:
        base = directory / 'scoring' / split / method
        reports[method] = read_json(base / 'scores.json')
        matches[method] = read_json(base / 'lir_matchings.json')
    if list(matches[METHODS[0]]) != list(matches[METHODS[1]]) or not set(matches[METHODS[0]]) <= set(ids):
        raise ValueError('Saved LIR matchings must use the same frozen subset.')
    eligible = sorted(matches[METHODS[0]])
    documents = Dataset(
        f'eval04-{split}', ARCHIVE, docids=eligible, load_annotations=False,
        load_ocr=False, cache_images=CachingConfig.OFF,
    )
    totals = {
        method: (Counter(), defaultdict(Counter), Counter(), Counter(), defaultdict(Counter))
        for method in METHODS
    }
    examples = {method: {} for method in METHODS}
    page_breakdown = {method: {} for method in METHODS}
    for document in documents:
        docid = document.docid
        with document:
            annotation = document.annotation
            annotations = [field for field in annotation.li_fields if field.fieldtype in LABELS['LIR']]
            if not annotations or any(
                'snapped_geometry' not in word
                for page in document.ocr.content['pages'] for block in page['blocks']
                for line in block['lines'] for word in line['words']
            ):
                raise ValueError('Expected eligible invoices with the frozen snapped OCR cache.')
            pcc = get_document_pccs(document)
        ocr = decode_ocr(archive.read(f'ocr/{docid}.json'))
        owner = ownership[docid]
        pages = owner['pages']
        if owner['ocr_sha256'] != ocr.input_sha256 or list(map(len, pages)) != list(map(len, ocr.pages)):
            raise ValueError('Ownership and frozen OCR words differ.')
        descriptions = [
            (gold, *boundary_group(gold, ocr.pages, pages)) for gold in annotations if gold.fieldtype == DESCRIPTION
        ]
        slice_name = 'single_page' if annotation.page_count == 1 else 'multiple_pages'
        for method in METHODS:
            matching = FieldMatching.from_dict(matches[method][docid])
            result = measure_lir(matching, annotations, pcc, descriptions)
            diagnostic, misses, fragments, duplicates, boundary = result
            for total, current in zip(totals[method], result):
                for key, value in current.items():
                    if isinstance(value, Counter):
                        total[key].update(value)
                    else:
                        total[key] += value
            page = page_breakdown[method].setdefault(slice_name, Counter())
            page.update({
                'documents': 1, 'TP': len(matching.matches),
                'FP': len(matching.false_positives), 'FN': len(matching.false_negatives),
                'row_agnostic_matches': diagnostic['row_agnostic_matches'],
            })
            flags = {
                'row_constraint': diagnostic['documents_with_more_matches_without_row_constraint'],
                'description_fragments': bool(fragments['misses_with_multiple_distinct_inner_fragments']),
                'duplicate_footprint': bool(duplicates['excess_unmatched_same_label_footprint']),
                'cross_owner_description_miss': boundary['cross_owner']['gold'] > boundary['cross_owner']['row_aware_matches'],
            }
            for flag, observed in flags.items():
                if observed:
                    examples[method].setdefault(flag, docid)

    result = {}
    for method in METHODS:
        diagnostics, misses, fragments, duplicates, boundary = totals[method]
        official = reports[method]
        if (
            len(eligible) != official['tasks']['LIR']['documents']
            or diagnostics['row_aware_matches'] != official['tasks']['LIR']['metrics']['TP']
            or diagnostics['documents_with_more_matches_without_row_constraint'] !=
            official['lir_error_documents'].get('fewer_matches_with_row_constraint', 0)
            or sum(chain.from_iterable(values.values() for values in misses.values())) !=
            official['tasks']['LIR']['metrics']['FN']
        ):
            raise ValueError('Diagnostics do not reproduce the saved EVAL-02 counts.')
        result[method] = {
            'metrics': {task: official['tasks'][task]['metrics'] for task in LABELS},
            'by_field': {task: official['tasks'][task]['by_field'] for task in LABELS},
            'text_by_field': {task: official['tasks'][task]['text_values'] for task in LABELS},
            'reliability': official['reliability'], 'line_item_diagnostics': diagnostics,
            'line_item_misses_by_field': misses, 'description_fragments': fragments,
            'duplicates_and_repetition': duplicates, 'description_window_groups': boundary,
            'line_item_page_slices': page_breakdown[method], 'private_example_document_ids': examples[method],
        }
    return result


def analyze(directory):
    directory = directory.resolve()
    if directory.parent != RUN_ROOT.resolve():
        raise ValueError('Select an EVAL-02 run directory.')
    plan = check_run(directory, verify())
    ownership_path = directory / 'analysis' / 'eval04-ownership.json'
    ownership = read_json(ownership_path)
    eval03_path = directory / 'analysis' / 'eval03.json'
    eval03 = read_json(eval03_path)
    plan_sha = sha256_file(directory / 'plan.json')
    if (
        plan['mode'] != 'reserved' or ownership['plan_sha256'] != plan_sha
        or eval03['evidence']['eval02_plan_sha256'] != plan_sha
        or eval03['evidence']['eval02_scores_sha256'] != sha256_file(directory / 'scoring' / 'summary.json')
        or set(ownership['documents']) != set(chain.from_iterable(plan['ids'].values()))
    ):
        raise ValueError('Expected ownership and EVAL-03 evidence from the scored reserved run.')
    with ZipFile(ARCHIVE) as archive:
        splits = {
            split: analyze_split(directory, split, plan['ids'][split], ownership['documents'], archive)
            for split in FINAL_SPLITS
        }
    return {
        'evidence': {'eval02_plan_sha256': plan_sha, 'eval03_sha256': sha256_file(eval03_path),
                     'ownership_sha256': sha256_file(ownership_path)},
        'primary_lir': eval03['primary_lir'], 'splits': splits,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    args = parser.parse_args()
    report = analyze(args.run_dir)
    directory = args.run_dir / 'analysis'
    with TemporaryDirectory(dir=directory) as stage:
        path = Path(stage) / 'eval04.json'
        write_json(path, report)
        path.replace(directory / path.name)
    print(f'Private error analysis: {directory / path.name}')


if __name__ == '__main__':
    main()
