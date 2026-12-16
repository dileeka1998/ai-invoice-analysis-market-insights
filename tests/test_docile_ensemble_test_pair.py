"""Offline synthetic tests for the secondary DocILE ensemble export."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from importlib.util import find_spec
from zipfile import ZipFile

from tools.docile_ensemble_test_pair import gate, verify_smoke
from tools.docile_roberta_inference import MEMBER, SafeError, extract, inference_code
from tools.docile_organizer_test_pair import make_submission
from research.data.prepare_docile_pilot import write_json
from research.model.train_invoice_model import sha256_file


class ArchiveTests(TestCase):
    def archive(self, *, second=False, tokenizer=True):
        data = BytesIO()
        with ZipFile(data, 'w') as z:
            z.writestr(MEMBER, b'validation')
            for n in ([1, 2] if second else [1]):
                prefix = f'checkpoints/roberta_base_with_synthetic_pretraining_{n}/'
                z.writestr(prefix + 'pytorch_model.bin', b'dummy')
                z.writestr(prefix + 'config.json', b'{}')
                if tokenizer:
                    z.writestr(prefix + 'tokenizer.json', b'{}')
                z.writestr(prefix + 'optimizer.pt', b'ignore')
                z.writestr(prefix + '../unexpected', b'ignore')
                z.writestr(prefix + 'custom.py', b'ignore')
        return ZipFile(data)

    def test_allowlist_and_release_identity(self):
        with TemporaryDirectory() as tmp, self.archive() as archive:
            dest = Path(tmp)
            manifest = extract(archive, dest, sha256(b'validation').hexdigest())
            self.assertEqual(set(manifest['files']), {'tokenizer.json', 'config.json', 'pytorch_model.bin'})
            self.assertEqual(set(manifest['files']), {p.name for p in dest.iterdir()})

    def test_incomplete_ambiguous_or_mismatched_checkpoint(self):
        for options in ({'second': True}, {'tokenizer': False}, {}):
            with TemporaryDirectory() as tmp, self.archive(**options) as archive:
                with self.assertRaises(SafeError):
                    extract(archive, Path(tmp), sha256(b'validation').hexdigest() if options else 'wrong')
                self.assertFalse(list(Path(tmp).iterdir()))

    def test_inference_avoids_evaluation_and_empty_ocr(self):
        src = ('            sorted_fields, clusters = get_sorted_field_candidates(ocr)\n'
               '    # Call DocILE evaluation\n    evaluate_dataset()\n')
        code = inference_code(src)
        self.assertIn('if not ocr:', code)
        self.assertNotIn('evaluate_dataset', code)
        for invalid in ['', src + src, src.split('#')[0]]:
            with self.assertRaises(ValueError):
                inference_code(invalid)


class PairTests(TestCase):
    def test_gate_checks_both_scoring_and_grouping(self):
        scores = {'raw': {'f1': .70124}, 'spots': {'f1': .734127}, 'priced': {'f1': .757694}}
        report = {'documents': 500, 'identical_roberta_documents': 490,
                  'cohorts': {'validation': {'scores': scores}}}
        gate(report, False)
        with self.assertRaises(ValueError):
            gate({**report, 'identical_roberta_documents': 489}, False)
        scores['priced']['f1'] -= .003
        with self.assertRaises(ValueError):
            gate(report, False)
        with self.assertRaises(ValueError):
            gate(report, True)

    def test_full_requires_matching_smoke(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            frozen = root / 'lock.json'
            write_json(frozen, {'version': 1})
            with self.assertRaises(ValueError):
                verify_smoke(root, frozen)
            write_json(root / 'smoke/summary.json', {'documents': 5, 'lock_sha256': sha256_file(frozen)})
            write_json(root / 'smoke-validation.json', {'documents': 5, 'identical_roberta_documents': 5})
            verify_smoke(root, frozen)
            write_json(frozen, {'version': 2})
            with self.assertRaises(ValueError):
                verify_smoke(root, frozen)

    @skipUnless(find_spec('docile'), 'Use the DocILE environment.')
    def test_stripped_control_matches_validation_and_date_rule(self):
        from docile.dataset import BBox, Field
        from docile.evaluation.pcc import PCC, PCCSet
        from tools.docile_ensemble_test_pair import variants
        from types import SimpleNamespace
        box = BBox(.1, .1, .2, .14)
        a = Field(BBox(.1, .1, .2, .11), 0, text='01/01/23')
        b = Field(BBox(.1, .13, .2, .14), 0, text='01/02/23')
        doc = SimpleNamespace(ocr=SimpleNamespace(content={'pages': [{'blocks': []}]},
                              get_all_words=lambda **kwargs: [a, b]))
        pcc = PCCSet([PCC(.15, .105, 0), PCC(.15, .135, 0)])
        raw = [Field(box, 0, .88, a.text + '\n' + b.text, 'line_item_date', 0).to_dict(),
               Field(BBox(.4, .1, .5, .11), 0, .99, '5', 'line_item_amount_gross', 0).to_dict(),
               Field(BBox(.6, .1, .7, .11), 0, 1., '1', 'line_item_unit_price_gross', 0).to_dict()]
        layout = [{k: v for k, v in raw[0].items() if k != 'text'}]
        blind, changes = variants(doc, raw, layout, pcc, validation=False)
        val, _ = variants(doc, raw, layout, pcc, validation=True)
        self.assertEqual(set(blind), {'spots', 'priced'})
        for arm in blind:
            self.assertEqual(blind[arm], val[arm])
        self.assertEqual(changes['priced'], 1)
        self.assertEqual(len(blind['priced']), 4)
        self.assertEqual(len(val['confidence_only']), 2)
        self.assertEqual(len(val['roberta_rules']), 4)

    @skipUnless(find_spec('docile'), 'Use the DocILE environment.')
    def test_partial_ids_rejected(self):
        from types import SimpleNamespace
        with self.assertRaises(ValueError):
            make_submission(SimpleNamespace(docids=['a', 'b']), {'a': []})
