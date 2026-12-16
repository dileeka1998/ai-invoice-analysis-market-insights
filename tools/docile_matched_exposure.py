"""Matched DocILE training replay versus familiar-layout validation adaptation."""
from argparse import ArgumentParser
from collections import defaultdict
from functools import partial
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from random import Random
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch
from zipfile import ZipFile

from research.data.prepare_docile_pilot import ROOT, connected_groups, write_json
from research.model.train_invoice_model import ARCHIVE, SEED, sha256_file, verify_archive
from tools.docile_blind_export import TEST_ARCHIVE, test_ids
from tools.docile_full_label_trial import (
    CHECKPOINT, DESCRIPTION, LABEL_COUNT, MODEL_DIR, encoded_pages, fitting_order, hardness,
    organizer_source, organizer_targets, poppler_directory, train,
)
from tools.docile_organizer_reproduction import compare, run_organizer_inference

RUNS = ROOT / '.local-runs/docile-organizer-reproduction'
BASE = RUNS / 'full-20261215-070724-669'
UPSTREAM = RUNS / 'upstream'
TRACE = RUNS / 'description-pilot-20261215-072916-069/tag-trace-20261215-080752-399/description-tag-trace.json'
REVIEW = RUNS / 'within-row-description-merge-20261215-140411-921/join-review.json'
ARMS = ('control', 'treatment')
FEATURES = ('descriptions', 'fields', 'items', 'ocr_words', 'pages')
SAMPLE = 20


def read(path):
    return json.loads(path.read_bytes())


def profiles(archive, records, ids, clusters):
    """Profile only the first description-bearing page. No predictions enter selection."""
    result = defaultdict(list)
    for docid in sorted(ids):
        record = records[docid]
        cluster = record['metadata']['cluster_id']
        if cluster not in clusters:
            continue
        fields = record['line_item_extractions']
        page = min((f['page'] for f in fields if f['fieldtype'] == DESCRIPTION), default=None)
        if page is None:
            continue
        fields = [f for f in fields if f['page'] == page]
        ocr = json.loads(archive.read(f'ocr/{docid}.json'))['pages']
        words = sum(len(line['words']) for block in ocr[page]['blocks'] for line in block['lines'])
        result[cluster].append({
            'document_id': docid, 'page': page, 'pages': len(ocr), 'ocr_words': words,
            'fields': len(fields), 'items': len({f['line_item_id'] for f in fields}),
            'descriptions': sum(f['fieldtype'] == DESCRIPTION for f in fields),
        })
    return result


def match(control, treatment):
    from scipy.optimize import linear_sum_assignment

    def cost(a, b):
        return sum(abs(a[k] - b[k]) / max(1, a[k], b[k]) for k in FEATURES)

    pairs = []
    for cluster in sorted(control.keys() & treatment.keys()):
        left, right = control[cluster], treatment[cluster]
        rows, cols = linear_sum_assignment([[cost(a, b) for b in right] for a in left])
        for i, j in zip(rows, cols, strict=True):
            pairs.append({'cluster': cluster, 'control': left[i], 'treatment': right[j]})
    Random(SEED).shuffle(pairs)
    return pairs


def sample_pairs(pairs):
    # Probe one pair per layout before looking at any loss.
    seen, sample = set(), []
    for pair in pairs:
        if pair['cluster'] not in seen:
            sample.append(pair)
            seen.add(pair['cluster'])
        if len(sample) == SAMPLE:
            break
    if len(sample) != SAMPLE:
        raise ValueError('Insufficient distinct layouts for the prespecified probe.')
    return sample


def cohorts(records, training, validation, reviewed):
    layout = {i: r['metadata']['cluster_id'] for i, r in records.items()}
    if None in layout.values() or training & validation or not reviewed <= validation:
        raise ValueError('Invalid release split, unknown layout or unexpected reviewed ID.')
    seen = {layout[i] for i in training}
    zero = {i for i in validation if layout[i] not in seen}
    strict = set()
    for group in connected_groups(records):
        if (training | reviewed).isdisjoint(group):
            strict.update(group)
    if not strict <= zero:
        raise ValueError('Strict cohort must be contained in the zero-shot cohort.')
    return zero, strict


def make_plan(revision):
    report = read(BASE / 'comparison.json')
    checkpoint_hash = sha256_file(BASE / CHECKPOINT / 'pytorch_model.bin')
    if report['checkpoint_sha256'] != checkpoint_hash or report['upstream_revision'] != revision:
        raise ValueError('Frozen checkpoint or upstream revision mismatch.')
    archive_hash = verify_archive()
    fitting = set(fitting_order())
    reviewed = {item['document_id'] for item in read(TRACE)['case_traces'] + read(REVIEW)['joins']}
    with ZipFile(ARCHIVE) as archive, ZipFile(TEST_ARCHIVE) as test:
        test_ids(test, archive)
        training, validation = (set(json.loads(archive.read(f'{split}.json'))) for split in ('train', 'val'))
        records = {i: json.loads(archive.read(f'annotations/{i}.json')) for i in training | validation}
        zero, strict = cohorts(records, training, validation, reviewed)
        cluster = {i: r['metadata']['cluster_id'] for i, r in records.items()}
        if (len(zero), len({cluster[i] for i in zero}), len(strict)) != (124, 60, 108):
            raise ValueError('Unexpected holdout membership. Recheck manifests and inspected examples.')
        familiar = validation - zero
        common = {cluster[i] for i in fitting} & {cluster[i] for i in familiar}
        pairs = match(profiles(archive, records, fitting, common),
                      profiles(archive, records, familiar, common))
        used = set()
        for pair in pairs:
            for arm, allowed in zip(ARMS, (fitting, familiar), strict=True):
                i = pair[arm]['document_id']
                if i in used or i not in allowed or cluster[i] != pair['cluster']:
                    raise ValueError('Repeated, cross-layout or out-of-split adaptation document.')
                used.add(i)
        # The strict subset excludes all transitive training/source links. Keep the official
        # zero-shot definition intact and disclose shared source groups separately.
        linked = set()
        for group in connected_groups(records):
            if not used.isdisjoint(group):
                linked.update(zero.intersection(group))
        if strict & linked:
            raise ValueError('A strict holdout component touches adaptation data.')
        def pdf_hashes(ids):
            return {sha256(archive.read(f'pdfs/{i}.pdf')).hexdigest() for i in ids}
        if pdf_hashes(used) & pdf_hashes(zero):
            raise ValueError('Identical PDF in adaptation and holdout.')
    return {
        'scope': 'development only, fitting replay vs familiar validation, raw organizer decoder',
        'upstream_revision': revision, 'checkpoint_sha256': checkpoint_hash, 'archive_sha256': archive_hash,
        'seed': SEED, 'pairs': pairs, 'layouts': len({p['cluster'] for p in pairs}),
        'zero': sorted(zero), 'strict': sorted(strict), 'linked_to_adaptation': sorted(linked),
        'holdout_layouts': {i: cluster[i] for i in zero}, 'reviewed': sorted(reviewed),
        'totals': {arm: {k: sum(p[arm][k] for p in pairs) for k in FEATURES} for arm in ARMS},
    }


def dataset(ids):
    from docile.dataset import CachingConfig, Dataset
    return Dataset('matched-exposure', ARCHIVE, docids=ids, load_annotations=False,
                   load_ocr=False, cache_images=CachingConfig.OFF)


def load_model():
    import torch
    from my_layoutlmv3 import MyLayoutLMv3ForTokenClassification
    from transformers import AutoConfig
    torch.manual_seed(SEED)
    # Preserve the released LayoutLMv3 config so the upstream AutoConfig reload works.
    config = AutoConfig.from_pretrained(BASE / CHECKPOINT, local_files_only=True)
    model, info = MyLayoutLMv3ForTokenClassification.from_pretrained(
        BASE / CHECKPOINT, config=config, local_files_only=True, output_loading_info=True)
    if model.config.num_labels != LABEL_COUNT or any(info.get(k) for k in
            ('missing_keys', 'unexpected_keys', 'mismatched_keys', 'error_msgs')):
        raise ValueError('Expected complete organizer classifier and backbone.')
    return model


def measure(logits, target, valid, labels):
    import torch.nn.functional as F
    if not valid.any():
        raise ValueError('No valid OCR tokens.')
    losses = F.binary_cross_entropy_with_logits(logits, target.float(), reduction='none')
    token_losses = losses[valid]
    descriptions = [labels[f'{tag}-{DESCRIPTION}'] for tag in ('B', 'I')]
    boundaries = [labels[tag] for tag in ('B-LI', 'E-LI')]
    metrics = {'loss': losses.mean().item(), 'valid_loss': token_losses.mean().item(),
               'description_loss': token_losses[:, descriptions].mean().item(),
               'boundary_loss': token_losses[:, boundaries].mean().item(),
               'valid_tokens': int(valid.sum()), **hardness(logits, target, labels)}
    if not all(isfinite(v) for v in metrics.values()):
        raise ValueError('Non-finite probe metric.')
    return metrics


def summarize(rows, pairs):
    summary = {}
    for arm in ARMS:
        values = [row[arm] for row in rows]
        summary[arm] = {k: median(v[k] for v in values) for k in
                        ('loss', 'valid_loss', 'description_loss', 'boundary_loss')}
        summary[arm]['error_pages'] = sum(v['hardness'] > 0 for v in values)
    c, t = (summary[arm]['valid_loss'] for arm in ARMS)
    summary['valid_loss_ratio'] = t / c if c else None
    summary['checks'] = {
        'sample': len(rows) == SAMPLE and len({r['cluster'] for r in rows}) == SAMPLE,
        'pairs': len(pairs) >= 100, 'layouts': len({p['cluster'] for p in pairs}) >= 50,
        'loss': c > 0 and t >= 100 * c, 'errors': summary['treatment']['error_pages'] >= 5,
    }
    return summary


def probe(plan, processor, helpers):
    import torch
    model = load_model().eval()
    sample = sample_pairs(plan['pairs'])
    data = dataset([p[a]['document_id'] for p in sample for a in ARMS])
    rows = []
    with torch.inference_mode():
        for pair in sample:
            row = {'cluster': pair['cluster']}
            for arm in ARMS:
                entry = pair[arm]
                first = next(encoded_pages(data[entry['document_id']], processor, model.config.label2id, helpers), None)
                if first is None or first[0] != entry['page']:
                    raise ValueError('No encoded description on planned page. Recheck eligibility.')
                _, inputs, target = first
                valid = torch.tensor([[i is not None for i in inputs.word_ids(w)] for w in range(len(target))])
                row[arm] = {'document_id': entry['document_id'], 'page': first[0],
                            **measure(model(**inputs).logits, target, valid, model.config.label2id)}
            rows.append(row)
            print(f'Probed {len(rows)}/{SAMPLE} pairs.', flush=True)
    return {'rows': rows, 'summary': summarize(rows, plan['pairs'])}



def smoke(plan, source, processor, helpers, poppler):
    # Use five familiar validation documents outside the adaptation set. Do not use
    # holdout scores to debug or choose the recipe.
    with ZipFile(ARCHIVE) as archive:
        val = set(json.loads(archive.read('val.json')))
    unused = val - set(plan['zero']) - {p['treatment']['document_id'] for p in plan['pairs']}
    ids = sorted(unused)[:5]
    if len(ids) != 5:
        raise ValueError('Need five separate development documents for smoke scoring.')
    result = {}
    for arm in ARMS:
        model = load_model()
        row = sample_pairs(plan['pairs'])[0][arm]
        history = train(model, dataset([row['document_id']]), processor, helpers, [row], 'cpu')
        with TemporaryDirectory(dir=RUNS) as temp:
            checkpoint = Path(temp) / 'checkpoint'
            model.save_pretrained(checkpoint, safe_serialization=True)
            del model
            out = Path(temp) / 'validation'
            data = dataset(ids)
            run_organizer_inference(source, data, checkpoint, out, poppler, evaluate=False)
            scores = compare(data, read(out / 'val_predictions_LIR.json'), read(BASE / 'val_predictions_LIR.json'))
            result[arm] = {'update': history[0], 'scores': scores}
    return {'documents': ids, 'arms': result, 'scope': 'one update per arm, pipeline check only'}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['plan', 'probe', 'smoke'])
    parser.add_argument('--study', type=Path, required=True)
    args = parser.parse_args()
    started = perf_counter()
    study = args.study.resolve()
    if study.parent != RUNS.resolve():
        parser.error('Use a study directory directly under .local-runs/docile-organizer-reproduction.')
    output = study / f'{args.stage}.json'
    if output.exists():
        parser.error('This stage has already been recorded.')
    source, revision = organizer_source(UPSTREAM)
    plan = make_plan(revision)
    if args.stage == 'plan':
        study.mkdir(exist_ok=False)
        write_json(output, plan)
        print(f"Planned {len(plan['pairs'])} pairs across {plan['layouts']} layouts.")
        print(plan['totals'])
        print('Zero-shot, strict, linked:', *(len(plan[k]) for k in ('zero', 'strict', 'linked_to_adaptation')))
        return
    if read(study / 'plan.json') != plan:
        raise ValueError('Plan no longer matches the release, model, selection or holdouts.')
    import torch
    from docile.dataset import document_images
    from transformers import LayoutLMv3Processor
    torch.set_num_threads(4)
    processor = LayoutLMv3Processor.from_pretrained(MODEL_DIR, apply_ocr=False, local_files_only=True)
    helpers = organizer_targets(source)
    poppler = poppler_directory(None, UPSTREAM)
    with patch.object(document_images, 'convert_from_bytes',
                      partial(document_images.convert_from_bytes, poppler_path=poppler)):
        if args.stage == 'probe':
            report = probe(plan, processor, helpers)
            print(json.dumps(report['summary'], indent=2))
        else:
            report = smoke(plan, source, processor, helpers, poppler)
    report.update(plan_sha256=sha256_file(study / 'plan.json'), seconds=perf_counter() - started)
    write_json(output, report)
    print(f"Finished in {report['seconds']:.1f}s. Report: {output}")


if __name__ == '__main__':
    main()
