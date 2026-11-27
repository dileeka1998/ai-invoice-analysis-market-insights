"""Exercise preparation publication with synthetic archives, never DocILE data."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from research.data import prepare_docile_pilot as pilot


class PilotPublicationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.archive = self.root / 'fictional.zip'
        self.output = self.root / '.local-data' / 'preparation'
        self.root_patch = patch.object(pilot, 'ROOT', self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)

    def write_archive(self, include_ocr=True):
        ids = [f'fictional-{index}' for index in range(4)]
        with ZipFile(self.archive, 'w') as archive:
            archive.writestr('train.json', json.dumps(ids))
            archive.writestr('val.json', json.dumps(['reserved-fictional']))
            # A valid run must never open this intentionally invalid annotation.
            archive.writestr('annotations/reserved-fictional.json', 'DO NOT READ')
            for index, docid in enumerate(ids):
                archive.writestr(f'annotations/{docid}.json', json.dumps({
                    'metadata': {'document_type': 'tax_invoice', 'language': 'eng',
                                 'page_count': 1, 'cluster_id': index},
                    'field_extractions': [],
                    'line_item_extractions': [{'fieldtype': 'line_item_description'}],
                }))
                archive.writestr(f'pdfs/{docid}.pdf', b'fictional bytes; not a real PDF')
                if include_ocr:
                    archive.writestr(f'ocr/{docid}.json', '{}')

    def test_missing_resource_leaves_no_output_and_retry_succeeds(self):
        self.write_archive(include_ocr=False)
        with self.assertRaisesRegex(ValueError, 'Missing pilot ocr resource'):
            pilot.prepare(self.archive, self.output)
        self.assertFalse(self.output.exists())

        self.write_archive()
        report = pilot.prepare(self.archive, self.output)
        self.assertEqual(report['pilot_documents'], 3)
        self.assertEqual(report['validation_annotation_files_read'], 0)
        self.assertTrue((self.output / 'pilot/train.json').is_file())

    def test_write_failure_does_not_publish_partial_manifests(self):
        self.write_archive()
        original_write = pilot.write_json

        def fail_profile(path, content):
            if path.name == 'training_profile.json':
                raise OSError('Simulated disk failure')
            original_write(path, content)

        with patch.object(pilot, 'write_json', side_effect=fail_profile):
            with self.assertRaisesRegex(OSError, 'Simulated disk failure'):
                pilot.prepare(self.archive, self.output)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.output.parent.iterdir()), [])

    def test_existing_preparation_is_preserved(self):
        self.write_archive()
        self.output.mkdir(parents=True)
        sentinel = self.output / 'keep.json'
        sentinel.write_text('existing preparation', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Output directory already exists'):
            pilot.prepare(self.archive, self.output)
        self.assertEqual(sentinel.read_text(encoding='utf-8'), 'existing preparation')

    def test_output_must_be_below_private_root_before_opening_archive(self):
        self.write_archive()
        with patch.object(pilot, 'ZipFile', side_effect=AssertionError('Archive opened before path check')):
            with self.assertRaisesRegex(ValueError, 'strict descendant'):
                pilot.prepare(self.archive, self.root / '.local-data')
        self.assertFalse((self.root / '.local-data').exists())

    def test_published_output_contains_complete_pilot(self):
        self.write_archive()
        report = pilot.prepare(self.archive, self.output)
        selected = json.loads((self.output / 'pilot/train.json').read_text(encoding='utf-8'))
        self.assertEqual(len(selected), report['pilot_documents'])
        self.assertTrue((self.output / 'training_profile.json').is_file())
        for docid in selected:
            for folder, extension in [('annotations', '.json'), ('ocr', '.json'), ('pdfs', '.pdf')]:
                self.assertTrue((self.output / 'pilot' / folder / f'{docid}{extension}').is_file())
        self.assertEqual(sorted(path.name for path in self.output.parent.iterdir()), ['preparation'])


if __name__ == '__main__':
    unittest.main()
