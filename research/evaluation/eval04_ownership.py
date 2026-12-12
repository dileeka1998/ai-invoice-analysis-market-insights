"""Reconstruct MODEL-04 word ownership from cached OCR, without model inference."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from research.data.prepare_docile_pilot import write_json
from research.data.shared_ocr import decode_ocr
from research.evaluation.freeze_experiment import FINAL_SPLITS, OUTPUT, verify
from research.evaluation.run_eval02 import RUN_ROOT, harness_hashes, workload
from research.model.layoutlmv3_inputs import MODEL_DIR, tokenize_text_page
from research.model.layoutlmv3_targets import first_subword_positions
from research.model.layoutlmv3_windows import SPECIAL_TOKENS, plan_windows, word_owners
from research.model.train_invoice_model import ARCHIVE, sha256_file


def reconstruct(directory):
    from transformers import LayoutLMv3TokenizerFast

    directory = directory.resolve()
    if directory.parent != RUN_ROOT.resolve():
        raise ValueError('Select an EVAL-02 run directory.')
    manifest = verify()
    path = directory / 'plan.json'
    plan = json.loads(path.read_bytes())
    completed = json.loads((directory / 'inference-completed.json').read_bytes())
    if (
        plan['mode'] != 'reserved' or plan['ids'] != workload(manifest, False)
        or plan['methods'] != manifest['methods'] or completed['plan_sha256'] != sha256_file(path)
        or plan['freeze_sha256'] != sha256_file(OUTPUT / 'manifest.json')
        or plan['harness_sources'] != harness_hashes()
    ):
        raise ValueError('Select the completed reserved EVAL-02 run.')
    tokenizer = LayoutLMv3TokenizerFast.from_pretrained(MODEL_DIR, local_files_only=True)
    settings = plan['methods']['layoutlmv3']
    result = {'plan_sha256': sha256_file(directory / 'plan.json'), 'documents': {}}
    with ZipFile(ARCHIVE) as archive:
        for split in FINAL_SPLITS:
            for docid in plan['ids'][split]:
                ocr = decode_ocr(archive.read(f'ocr/{docid}.json'))
                pages = []
                for words in ocr.pages:
                    if not words:
                        pages.append([])
                        continue
                    encoded = tokenize_text_page(tokenizer, words)
                    ids = encoded.word_ids()
                    positions = [position - 1 for position in first_subword_positions(ids, len(words))]
                    windows = plan_windows(len(ids) - SPECIAL_TOKENS, settings['overlap'], settings['max_tokens'])
                    pages.append(word_owners(positions, windows))
                result['documents'][docid] = {'ocr_sha256': ocr.input_sha256, 'pages': pages}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    args = parser.parse_args()
    result = reconstruct(args.run_dir)
    directory = args.run_dir / 'analysis'
    directory.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=directory) as stage:
        path = Path(stage) / 'eval04-ownership.json'
        write_json(path, result)
        path.replace(directory / path.name)
    print(f"Reconstructed ownership on {len(result['documents'])} invoices.")


if __name__ == '__main__':
    main()
