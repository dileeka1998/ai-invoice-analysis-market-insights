"""Run the organizer's final LayoutLMv3 checkpoint on annotated DocILE validation."""
from argparse import ArgumentParser
from collections import Counter
from functools import partial
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from unittest.mock import patch
from zipfile import ZipFile

from research.model.layoutlmv3_inputs import MODEL_DIR
from research.model.train_invoice_model import ARCHIVE, sha256_file
from tools.docile_validation_row_study import validation_ids
from tools.download_docile_pretraining import ARCHIVES, DESTINATION


CHECKPOINT = 'layoutlmv3_ours_with_synthetic_pretraining_315750'
MODEL_FILES = ('config.json', 'pytorch_model.bin')


def organizer_source(upstream):
    source = upstream / 'baselines' / 'NER' / 'docile_inference_NER_multilabel_layoutLMv3.py'
    if not source.is_file() or not (upstream / 'docile' / '__init__.py').is_file():
        raise ValueError('Choose a DocILE source checkout with the organizer inference script.')
    revision = subprocess.check_output(['git', '-C', str(upstream), 'rev-parse', 'HEAD'], text=True).strip()
    sys.path[:0] = [str(upstream), str(source.parent)]
    return source, revision


def extract_checkpoint(release, directory):
    directory.mkdir()
    for name in MODEL_FILES:
        with release.open(f'checkpoints/{CHECKPOINT}/{name}') as source, (directory / name).open('xb') as target:
            shutil.copyfileobj(source, target)


def poppler_directory(explicit, upstream):
    local = upstream.parent / 'poppler' / 'Library' / 'bin'
    directory = explicit if explicit is not None else local if local.is_dir() else None
    search_path = str(directory.resolve()) if directory is not None else None
    if not all(shutil.which(name, path=search_path) for name in ('pdfinfo', 'pdftoppm')):
        raise SystemExit('Poppler is required before inference. Pass --poppler-dir with the folder '
                         'containing pdfinfo and pdftoppm, or add that folder to PATH.')
    return search_path


def signatures(fields):
    # Row numbers are arbitrary identifiers. Compare field membership within each row.
    rows = {}
    for field in fields:
        rows.setdefault(field['line_item_id'], []).append(
            (field['page'], field['fieldtype'], tuple(field['bbox']))
        )
    return Counter(tuple(sorted(row)) for row in rows.values())


def compare(dataset, actual, reference, *, row_diagnostics=False):
    from docile.dataset import Field
    from docile.evaluation import evaluate_dataset

    def as_fields(predictions):
        return {docid: [Field.from_dict({k: v for k, v in field.items() if k != 'groups'})
                        for field in predictions[docid]] for docid in dataset.docids}

    if set(dataset.docids) != actual.keys() or not set(dataset.docids) <= reference.keys():
        raise ValueError('The predictions do not cover the expected validation invoices.')
    inferred, frozen = as_fields(actual), as_fields(reference)
    inferred_score = evaluate_dataset(dataset, {}, inferred)
    reference_score = evaluate_dataset(dataset, {}, frozen)
    report = {
        'inferred': inferred_score.get_metrics('lir'),
        'released': reference_score.get_metrics('lir'),
        'descriptions': {
            'inferred': inferred_score.get_metrics('lir', fieldtype='line_item_description'),
            'reference': reference_score.get_metrics('lir', fieldtype='line_item_description'),
        },
        'documents_with_identical_field_boxes_and_grouping': sum(
            signatures(actual[docid]) == signatures(reference[docid]) for docid in dataset.docids
        ),
    }
    if row_diagnostics:
        report['row_diagnostics'] = row_assignment_gap(dataset, inferred, frozen, report)
    return report


def row_assignment_gap(dataset, inferred, frozen, report):
    """Count location matches available when row membership is ignored."""
    from docile.evaluation.pcc import get_document_pccs
    from docile.evaluation.pcc_field_matching import get_matches

    # Include all LIR fields, even those outside the workspace's four-field experiment.
    predictions = {'inferred': inferred, 'reference': frozen}
    totals = {side: Counter(all_fields=0, descriptions=0) for side in predictions}
    for document in dataset:
        with document:
            pcc = get_document_pccs(document)
            gold = document.annotation.li_fields
            for side, fields in predictions.items():
                present = [field for field in fields[document.docid] if not field.use_only_for_ap]
                matching = get_matches(present, gold, pcc)
                totals[side]['all_fields'] += len(matching.matches)
                totals[side]['descriptions'] += len(matching.filter(fieldtype='line_item_description').matches)
    return {
        side: {
            'exact_without_row_constraint': dict(counts),
            'exact_with_row_constraint': {
                'all_fields': report['inferred' if side == 'inferred' else 'released']['TP'],
                'descriptions': report['descriptions'][side]['TP'],
            },
        }
        for side, counts in totals.items()
    }


def run_organizer_inference(source, dataset, checkpoint, output, poppler_path, *,
                           trace=None, split='val', archive=ARCHIVE, evaluate=True):
    import docile.dataset
    from docile.dataset import document_images
    import torch
    from transformers import LayoutLMv3Processor

    processor = LayoutLMv3Processor.from_pretrained(MODEL_DIR, apply_ocr=False, local_files_only=True)
    argv = [str(source), '--split', split, '--docile_path', str(archive), '--checkpoint', str(checkpoint),
            '--output_dir', str(output), '--merge_strategy', 'new']
    with (patch.object(sys, 'argv', argv), patch.object(docile.dataset, 'Dataset', return_value=dataset),
          patch.object(LayoutLMv3Processor, 'from_pretrained', return_value=processor),
          patch.object(document_images, 'convert_from_bytes',
                       partial(document_images.convert_from_bytes, poppler_path=poppler_path)),
          torch.inference_mode()):
        if trace is None and evaluate:
            runpy.run_path(str(source), run_name='__main__')
            return
        original = source.read_text(encoding='utf-8')
        if not evaluate:
            # The official test archive supplies OCR and page metadata but no scoreable gold fields.
            marker = '    # Call DocILE evaluation\n'
            sort_call = '            sorted_fields, clusters = get_sorted_field_candidates(ocr)\n'
            if original.count(marker) != 1 or original.count(sort_call) != 1:
                raise ValueError('Could not locate the upstream inference-only boundaries.')
            original = original.split(marker, 1)[0]
            original = original.replace(sort_call, '            if not ocr:\n                continue\n' + sort_call)
        if trace is not None:
            argv.append('--store_intermediate_results')
            anchor = '            scores = torch.sigmoid(outputs.logits)\n'
            if original.count(anchor) != 1:
                raise ValueError('Could not locate the description trace point in organizer inference.')
            original = original.replace(
                anchor, anchor + '            observe(doc_id, page, W, H, text_tokens, bboxes, encoding, scores, model.config)\n'
            )
        exec(compile(original, str(source), 'exec'),
             {'__name__': '__main__', '__file__': str(source), 'observe': trace})


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--upstream', type=Path, required=True, help='Checkout of rossumai/docile.')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--poppler-dir', type=Path, help='Folder containing pdfinfo and pdftoppm.')
    parser.add_argument('--checkpoint', type=Path, help='Evaluate a locally adapted checkpoint.')
    parser.add_argument('--baseline-run', type=Path, help='Compare with the frozen local baseline run.')
    parser.add_argument('--row-diagnostics', action='store_true', help='Compare exact field matches with and without rows.')
    parser.add_argument('--full', action='store_true', help='Run all 500 documents instead of the five-document smoke test.')
    args = parser.parse_args()
    upstream = args.upstream.resolve()
    source, revision = organizer_source(upstream)
    poppler_path = poppler_directory(args.poppler_dir, upstream)

    from docile.dataset import CachingConfig, Dataset
    import torch
    import transformers

    with ZipFile(ARCHIVE) as archive:
        ids = validation_ids(archive)
    if not args.full:
        ids = ids[:5]
    dataset = Dataset('organizer-reproduction', ARCHIVE, docids=ids, load_annotations=False,
                      load_ocr=False, cache_images=CachingConfig.OFF if args.full else CachingConfig.MEMORY)
    if args.checkpoint is not None and not (args.checkpoint / 'model.safetensors').is_file():
        raise ValueError('Expected a saved adapted checkpoint containing model.safetensors.')
    baseline = None
    if args.baseline_run is not None:
        baseline = json.loads((args.baseline_run / 'val_predictions_LIR.json').read_bytes())
        if not set(ids) <= baseline.keys():
            raise ValueError('The local baseline run does not cover the requested validation invoices.')
    args.output.mkdir(parents=True)
    checkpoint = args.checkpoint or args.output / CHECKPOINT
    with ZipFile(DESTINATION / ARCHIVES['synthetic']) as release:
        if args.checkpoint is None:
            extract_checkpoint(release, checkpoint)
        reference_path = 'predictions/layoutlmv3_ours_with_synthetic_pretraining/val_predictions_LIR.json'
        reference = json.loads(release.read(reference_path))

    run_organizer_inference(source, dataset, checkpoint, args.output, poppler_path)

    actual = json.loads((args.output / 'val_predictions_LIR.json').read_bytes())
    reference_type = 'organizer_release' if baseline is None else 'local_frozen_organizer'
    weights_name = 'pytorch_model.bin' if args.checkpoint is None else 'model.safetensors'
    report = {
        'scope': 'DocILE validation',
        'documents': len(ids),
        'upstream_revision': revision,
        'torch_version': torch.__version__,
        'transformers_version': transformers.__version__,
        'checkpoint_sha256': sha256_file(checkpoint / weights_name),
        'reference': reference_type,
        **compare(dataset, actual, reference if baseline is None else baseline, row_diagnostics=args.row_diagnostics),
    }
    if baseline is not None:
        report['baseline'] = report.pop('released')
    target = args.output / 'comparison.json'
    target.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))
    print(f'Comparison report: {target}')


if __name__ == '__main__':
    main()
