"""Measure the app's amount recovery helpers on saved DocILE tuning predictions."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from time import monotonic
from zipfile import ZipFile

from docile.dataset import Field

from contracts.docile_adapter import to_docile
from research.data.invoice_labels import LINE_ITEM_LABELS
from research.data.prepare_docile_pilot import write_json
from research.data.shared_ocr import decode_ocr
from research.model.train_invoice_model import ARCHIVE, sha256_file
from tools.audit_layoutlmv3_lir import read, saved_tuning_run
from tools.docile_amount_recovery import to_docile_recovered_lir
from tools.evaluate_lir_confidence import score_policies


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--limit', type=int, help='Optional short replay of the first N tuning invoices.')
    parser.add_argument('--seconds', type=int, default=240, help='Runtime budget. Pass 0 for no limit.')
    args = parser.parse_args()
    if args.output.exists() or args.seconds < 0 or (args.limit is not None and args.limit < 1):
        parser.error('Choose a new output and nonnegative runtime limit. Invoice limit must be positive.')
    evidence, saved_score, window, ids = saved_tuning_run()
    workload = ids[:args.limit]
    replay_stats = Counter()
    document_stats = {}

    with ZipFile(ARCHIVE) as archive:
        def predict(docid, _policies):
            record = read(window / 'extractions' / f'{docid}.json')
            source = decode_ocr(archive.read(f'ocr/{docid}.json'))
            original = [field for field in to_docile(record, 'LIR')[docid] if field['fieldtype'] in LINE_ITEM_LABELS]
            recovered, stats = to_docile_recovered_lir(record, source)
            replay_stats.update(stats)
            document_stats[docid] = stats
            return {'layoutlmv3': [Field.from_dict(field) for field in original],
                    'with_amount_recovery': [Field.from_dict(field) for field in recovered[docid]]}

        deadline = monotonic() + args.seconds if args.seconds else float('inf')
        scores = score_policies(workload, ('layoutlmv3', 'with_amount_recovery'), predict, deadline)

    if workload == ids:
        expected = saved_score['tasks']['LIR']['by_field']
        for label, metrics in expected.items():
            actual = scores['layoutlmv3']['by_field'][label]
            if any(actual[key] != metrics[key] for key in ('TP', 'FP', 'FN')):
                raise ValueError(f'Original replay did not reproduce the saved counts for {label}.')

    write_json(args.output, {'scope': 'DocILE tuning development replay', 'workload_documents': len(workload),
                             'checkpoint_sha256': saved_score['checkpoint_sha256'],
                             'archive_sha256': sha256_file(ARCHIVE), 'saved_score': evidence,
                             'scores': scores, 'changes': dict(replay_stats), 'documents': document_stats})
    for name, summary in scores.items():
        f1 = summary['f1']
        score_text = f'{f1:.2%}' if f1 is not None else 'unavailable'
        print(f"{name}: {score_text} LIR micro-F1 on {summary['eligible_invoices']} eligible invoices.")
    print(f'Changes: {dict(replay_stats)}')
    print(f'Development report: {args.output}')


if __name__ == '__main__':
    main()
