import unittest

from services.extraction.pipeline import configured_extractor
from services.extraction.predictions import extract


class ExtractionPipelineTests(unittest.TestCase):
    def test_default_and_explicit_rules_use_existing_extractor(self):
        self.assertIs(configured_extractor({}), extract)
        self.assertIs(configured_extractor({'EXTRACTION_PIPELINE': 'ocr-rules'}), extract)

    def test_invalid_pipeline_and_checkpoint_fail_before_claiming_work(self):
        with self.assertRaisesRegex(ValueError, 'EXTRACTION_PIPELINE'):
            configured_extractor({'EXTRACTION_PIPELINE': 'auto'})
        for checkpoint in ('', '../model.safetensors', 'model.bin', 'missing.safetensors'):
            with self.subTest(checkpoint=checkpoint), self.assertRaisesRegex(ValueError, 'LAYOUTLMV3_CHECKPOINT'):
                configured_extractor({'EXTRACTION_PIPELINE': 'layoutlmv3', 'LAYOUTLMV3_CHECKPOINT': checkpoint})
