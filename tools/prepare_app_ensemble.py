"""Prepare private, offline app assets from the pinned DocILE organizer release."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from textwrap import dedent, indent

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / '.local-runs/docile-organizer-reproduction'
OUTPUT = ROOT / '.local-models/docile_app_v1'
# rossumai/docile, revision 45f1f00d184664e23b0fb657574ce07b2bfac065, normalized LF.
SOURCES = {
    'docile_inference_NER_multilabel.py': '846ff2d1b6ff66f7a1232973ff0f2376ae767ad828793bde552fe5c4b2bf4457',
    'docile_inference_NER_multilabel_layoutLMv3.py': 'cbe7cbdbc4d77202ed5717120992ff3844d8948df5f3caf8ed0e608cbcd186d8',
    'helpers.py': '4f11f03cc52401af10dac3ebaeba06617a3bfe44eac83a71abce6d0d5ee93559',
    'my_layoutlmv3.py': '0788e80732d5db861acc9e0261e6caa85e8b320873e2b73292827b24fee1cd20',
    'my_roberta_multilabel.py': 'cbba830c5731d8f07da9482353d5bc396d314ce7cc716729021d276cb6b3b780',
}
ADAPTED = {
    **SOURCES,
    '__init__.py': sha256(b'').hexdigest(),
    'docile_inference_NER_multilabel.py': '0094dcbc2904a865f2db2467e0a011039bebe7d091c83d3732e5f396beb662f1',
    'docile_inference_NER_multilabel_layoutLMv3.py': '94916c2284050d207f4cf6ad7cea5170b290c44fac7a22efd1887d3534f5eeca',
}
WEIGHTS = {
    'layout/config.json': '7dd4bccdbfa6adb1bf414c37bfbaa5206bab847318c9b7a876eb8cbd87ec4b88',
    'layout/pytorch_model.bin': '3bcd1153df2e408d812ac2ad6ed392a699366436bd9905668014bf0a448547ce',
    'roberta/config.json': 'b0082b903bddecd71b1e27a4c933c6d369bce0400c31b5b4d03e8de07e41824b',
    'roberta/merges.txt': 'fe36cab26d4f4421ed725e10a2e9ddb7f799449c603a96e7f29b5a3c82a95862',
    'roberta/pytorch_model.bin': '2451fa018cf8ed969b00d581c54ede0dd6f5b8c91974ccfea26850c70207b9fd',
    'roberta/special_tokens_map.json': '06e405a36dfe4b9604f484f6a1e619af1a7f7d09e34a8555eb0b77b66318067f',
    'roberta/tokenizer.json': '0ceee422319aef44dcde3d585bad1f844830b5e006939ea06623c0badbdab9c5',
    'roberta/tokenizer_config.json': 'df5a7d7513a6f749f6e7a1e34d978690dcc5243c71d186b94dea9cbdcabcb79a',
    'roberta/vocab.json': 'ed19656ea1707df69134c4af35c8ceda2cc9860bf2c3495026153a133670ab5e',
}


def adapt(source):
    """Expose just the pinned document loop. No CLI, annotation access, file writes or scoring."""
    helpers, main = source.split('if __name__ == "__main__":')
    body = main.split('    for document in tqdm(dataset):\n')[1].split(
        '        # add final predictions to docid_to_lir_predictions mapping')[0]
    if 'docid_to_lir_predictions[' in body or 'all_fields_final.append(' not in body:
        raise ValueError('Unexpected organizer inference boundaries')
    helpers = helpers.replace('from helpers import', 'from .helpers import').replace('from my_', 'from .my_')
    return (helpers + 'def infer(document, model, encoder):\n'
            '    from types import SimpleNamespace\n'
            '    args = SimpleNamespace(merge_strategy="new", store_intermediate_results=False, overlap_thr=0.5)\n'
            '    device, config, stride = "cpu", model.config, 0\n'
            '    processor = tokenizer = encoder\n'
            '    crop_bboxes = line_item_bboxes = None\n'
            '    predict_li_by_NER = True\n' + indent(dedent(body), '    ') +
            '\n    return [f.to_dict() for f in all_fields_final if f.fieldtype in LIR_FIELDTYPES]\n')


def check_assets(folder):
    for name, expected in {**ADAPTED, **WEIGHTS}.items():
        digest = sha256()
        with (folder / name).open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(chunk)
        if digest.hexdigest() != expected:
            raise ValueError(f'Unexpected model file {name}')


def prepare(ner, layout, roberta):
    modules = {'__init__.py': ''}
    for name, expected in SOURCES.items():
        source = (ner / name).read_text(encoding='utf-8')
        if sha256(source.encode()).hexdigest() != expected:
            raise ValueError(f'Unexpected DocILE source {name}')
        modules[name] = adapt(source) if name.startswith('docile_inference') else source
        compile(modules[name], name, 'exec')
    OUTPUT.parent.mkdir(exist_ok=True)
    if not OUTPUT.exists():
        with TemporaryDirectory(dir=OUTPUT.parent) as tmp:
            stage = Path(tmp) / OUTPUT.name
            stage.mkdir()
            for name, source in modules.items():
                (stage / name).write_bytes(source.encode())
            for relative in WEIGHTS:
                group, name = relative.split('/')
                (stage / group).mkdir(exist_ok=True)
                shutil.copyfile((layout if group == 'layout' else roberta) / name, stage / relative)
            check_assets(stage)
            stage.rename(OUTPUT)
    check_assets(OUTPUT)
    print('Verified offline worker assets in', OUTPUT)


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--ner', type=Path, default=RUNS / 'upstream/baselines/NER')
    parser.add_argument('--layout', type=Path, default=RUNS / 'full-20261215-070724-669'
                        / 'layoutlmv3_ours_with_synthetic_pretraining_315750')
    parser.add_argument('--roberta', type=Path, default=ROOT / '.local-data/docile/pretraining/docile-roberta-base-synthetic')
    args = parser.parse_args()
    prepare(args.ner, args.layout, args.roberta)
