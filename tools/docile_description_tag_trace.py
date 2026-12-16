"""Trace selected high-OCR description misses through organizer inference."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import json
from pathlib import Path
from zipfile import ZipFile

from research.data.prepare_docile_pilot import write_json
from research.model.train_invoice_model import ARCHIVE, sha256_file
from tools.docile_organizer_finetune import DESCRIPTION
from tools.docile_organizer_reproduction import (
    organizer_source, poppler_directory, run_organizer_inference, signatures,
)
from tools.docile_validation_row_study import validation_ids


CASES = ('no_pcc_overlap', 'exact_without_row_assignment', 'near_match_cuts_description_short',
         'multiple_fragments_cover_description', 'near_match_includes_extra_text')


def raw_observer(raw, *, include_competitors=False):
    def observe(docid, page, width, height, words, boxes, encoding, scores, config):
        from docile.dataset import BBox, LIR_FIELDTYPES

        labels = [config.label2id[f'{tag}-{DESCRIPTION}'] for tag in ('B', 'I')]
        probabilities = scores[:, :, labels].cpu().tolist()
        maxima = [[0.0, 0.0] for _ in words]
        competitors = [('', 0.0) for _ in words]
        if include_competitors:
            competing_ids = [index for index, label in config.id2label.items()
                             if label == 'O-LIR' or (label[2:] in LIR_FIELDTYPES and index not in labels)]
            competitive_scores, competitive_indices = scores[:, :, competing_ids].max(dim=-1)
            competitive_scores = competitive_scores.cpu().tolist()
            competitive_indices = competitive_indices.cpu().tolist()
        for window, window_scores in enumerate(probabilities):
            for token, (word_id, pair) in enumerate(zip(encoding.word_ids(window), window_scores, strict=True)):
                if word_id is not None:
                    maxima[word_id] = [max(before, after)
                                       for before, after in zip(maxima[word_id], pair, strict=True)]
                    if include_competitors and competitive_scores[window][token] > competitors[word_id][1]:
                        index = competing_ids[competitive_indices[window][token]]
                        competitors[word_id] = config.id2label[index], competitive_scores[window][token]
        records = []
        for word, box, (begin, inside), (label, score) in zip(words, boxes, maxima, competitors, strict=True):
            if not word:
                continue
            record = {'text': word, 'bbox': BBox(*box).to_relative_coords(width, height).to_tuple(),
                      'begin_score': begin, 'inside_score': inside, 'raw_positive': max(begin, inside) > .5}
            if include_competitors:
                record.update(competing_label=label, competing_score=score)
            records.append(record)
        raw[docid][page] = records
    return observe


def trace_cases(cases, raw, intermediate):
    from docile.dataset import BBox

    selected = defaultdict(set)
    for docid, fields in intermediate.items():
        for field in fields:
            if field['fieldtype'] == DESCRIPTION:
                selected[docid, field['page'], tuple(field['bbox']), field['text']].add(field['line_item_id'])

    rows = []
    outcome_counts = defaultdict(Counter)
    for case in cases:
        docid, page = case['document_id'], case['page'] - 1
        gold = BBox(*case['gold_bbox'])
        traced_words = []
        for word in raw[docid][page]:
            bbox = BBox(*word['bbox'])
            if bbox.area > 0 and bbox.intersection(gold).area >= .5 * bbox.area:
                row_ids = selected[docid, page, word['bbox'], word['text']]
                traced_words.append({**word, 'chosen_for_description': bool(row_ids),
                                     'pre_merge_rows': sorted(row_ids, key=lambda value: (value is not None, value))})
        if not traced_words:
            raise ValueError('No traced OCR words present for a selected high-recall description.')
        raw_positive = sum(word['raw_positive'] for word in traced_words)
        pre_merge = sum(word['chosen_for_description'] for word in traced_words)
        if pre_merge > raw_positive or any(word['chosen_for_description'] and not word['raw_positive']
                                           for word in traced_words):
            raise ValueError('A selected description word has no raw description tag.')
        if pre_merge == len(traced_words):
            outcome = 'all_words_selected_before_merge'
        elif raw_positive == len(traced_words):
            outcome = 'word_label_selection_dropped_tags'
        elif raw_positive == 0:
            outcome = 'no_raw_description_tags'
        else:
            outcome = 'raw_tags_miss_some_words'
        outcome_counts[case['geometry']][outcome] += 1
        rows.append({**case, 'outcome': outcome, 'ocr_words': len(traced_words), 'raw_positive': raw_positive,
                     'pre_merge_description_words': pre_merge, 'words': traced_words})
    return rows, outcome_counts


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--upstream', type=Path, required=True)
    parser.add_argument('--checkpoint', type=Path, required=True)
    parser.add_argument('--diagnostics', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--poppler-dir', type=Path)
    args = parser.parse_args()
    source, revision = organizer_source(args.upstream.resolve())
    poppler = poppler_directory(args.poppler_dir, args.upstream.resolve())

    from docile.dataset import CachingConfig, Dataset
    import torch

    diagnostic = json.loads(args.diagnostics.read_bytes())
    comparison = json.loads((args.diagnostics.parent / 'comparison.json').read_bytes())
    if revision != comparison['upstream_revision']:
        raise ValueError('The upstream checkout differs from the saved validation run.')
    if sha256_file(args.checkpoint / 'model.safetensors') != diagnostic['checkpoint_sha256']:
        raise ValueError('The checkpoint differs from the one used for the description diagnostic.')
    final_path = args.diagnostics.parent / 'val_predictions_LIR.json'
    if sha256_file(final_path) != diagnostic['prediction_sha256']:
        raise ValueError('The saved predictions differ from the input to the description diagnostic.')
    saved = json.loads(final_path.read_bytes())
    cases = [{**case, 'geometry': group} for group in CASES for case in diagnostic['examples'][group]
             if case['ocr_word_recall'] is not None and case['ocr_word_recall'] >= diagnostic['thresholds']['ocr_word_recall']]
    ids = sorted({case['document_id'] for case in cases})
    with ZipFile(ARCHIVE) as archive:
        if not ids or not set(ids) <= set(validation_ids(archive)):
            raise ValueError('Trace cases must come from the official validation split.')
    dataset = Dataset('description-tag-trace', ARCHIVE, docids=ids, load_annotations=False,
                      load_ocr=False, cache_images=CachingConfig.MEMORY)
    raw = defaultdict(dict)
    args.output.mkdir(parents=True)
    torch.set_num_threads(4)
    run_organizer_inference(source, dataset, args.checkpoint, args.output, poppler, trace=raw_observer(raw))
    repeated = json.loads((args.output / 'val_predictions_LIR.json').read_bytes())
    if repeated.keys() != set(ids) or any(signatures(repeated[docid]) != signatures(saved[docid]) for docid in ids):
        raise ValueError('Traced inference changed the saved field boxes or row membership.')
    intermediate = json.loads((args.output / 'val_intermediate_predictions.json').read_bytes())
    rows, counts = trace_cases(cases, raw, intermediate)
    report = {'scope': 'selected high-OCR DocILE validation examples', 'documents': len(ids),
              'cases': len(rows), 'final_predictions_reproduced': len(ids),
              'checkpoint_sha256': diagnostic['checkpoint_sha256'], 'upstream_revision': revision,
              'outcomes': counts, 'case_traces': rows}
    target = args.output / 'description-tag-trace.json'
    write_json(target, report)
    print(json.dumps({key: value for key, value in report.items() if key != 'case_traces'}, indent=2))
    print(f'Description tag trace: {target}')


if __name__ == '__main__':
    main()
