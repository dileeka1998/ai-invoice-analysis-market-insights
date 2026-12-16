from io import BytesIO
from types import SimpleNamespace
import unittest
from zipfile import ZipFile

from tools.docile_pretraining_study import checkpoint_member, select_backbone


class DocilePretrainingTests(unittest.TestCase):
    def test_selects_intermediate_synthetic_weights(self):
        with ZipFile(BytesIO(), 'w') as archive:
            archive.writestr('checkpoints/layoutlmv3_ours_synthetic_pretraining_187500/pytorch_model.bin', b'')
            archive.writestr('checkpoints/layoutlmv3_ours_with_synthetic_pretraining_158436/pytorch_model.bin', b'')
            self.assertEqual(checkpoint_member(archive, 'synthetic'),
                             'checkpoints/layoutlmv3_ours_synthetic_pretraining_187500/pytorch_model.bin')

    def test_requires_complete_backbone_and_skips_the_original_classifier(self):
        expected = {'encoder.weight': SimpleNamespace(shape=(4, 4))}
        encoder = SimpleNamespace(shape=(4, 4))
        head = SimpleNamespace(shape=(2, 4))
        self.assertEqual(select_backbone({'model.layoutlmv3.encoder.weight': encoder,
                                         'model.classifier.weight': head}, expected), {'encoder.weight': encoder})
        with self.assertRaisesRegex(ValueError, 'coverage failed'):
            select_backbone({'layoutlmv3.encoder.weight': head}, expected)
        with self.assertRaisesRegex(ValueError, 'coverage failed'):
            select_backbone({'model.encoder.weight': encoder, 'encoder.weight': encoder}, expected)
