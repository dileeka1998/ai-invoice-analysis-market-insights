import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from research.data.audit_docile_splits import MANIFESTS, audit_splits
from research.data.freeze_docile_evaluation import Fingerprint, duplicate_pairs, evaluation_sets, publish


class SplitAuditTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.manifests = self.root / 'manifests'
        self.manifests.mkdir()
        self.archive = self.root / 'fixture.zip'
        for split, documents in {
            'released': ['fit', 'tune', 'other'],
            'reserved': ['reserved'],
            'eligible': ['fit', 'tune'],
            'fitting': ['fit'],
            'tuning': ['tune'],
            'pilot': ['fit'],
        }.items():
            self.write_manifest(split, documents)
        with ZipFile(self.archive, 'w') as archive:
            archive.writestr('train.json', '["fit", "tune", "other"]')
            archive.writestr('val.json', '["reserved"]')
            for document in ['fit', 'tune']:
                archive.writestr(f'annotations/{document}.json', '{"metadata":{"cluster_id":7}}')
            # The fixture contains no reserved annotation. The audit needs only its PDF.
            for document, pdf in {
                'fit': b'same', 'tune': b'tuning', 'other': b'other', 'reserved': b'same',
            }.items():
                archive.writestr(f'pdfs/{document}.pdf', pdf)

    def write_manifest(self, split, documents):
        path = self.manifests / f'{MANIFESTS[split]}.json'
        path.write_text(json.dumps(documents), encoding='utf-8')

    def test_reports_cross_split_pdf_and_training_layout_overlap(self):
        report = audit_splits(self.archive, self.root)
        self.assertEqual(report['fitting_tuning_shared_layout_or_source_groups'], 1)
        self.assertEqual(report['byte_identical_pdf_groups'], 1)
        self.assertEqual(report['byte_identical_groups_across_split_pairs'], {'fitting:reserved': 1})
        self.assertEqual(report['reserved_annotations_opened'], 0)

    def test_rejects_pilot_membership_outside_fitting(self):
        self.write_manifest('pilot', ['tune'])
        with self.assertRaisesRegex(ValueError, 'Pilot IDs must all be in fitting'):
            audit_splits(self.archive, self.root)


class EvaluationPolicyTests(unittest.TestCase):
    def test_publication_stays_private_and_preserves_existing_manifests(self):
        with TemporaryDirectory() as temporary, patch(
            'research.data.freeze_docile_evaluation.ROOT', Path(temporary),
        ):
            target = Path(temporary) / '.local-data' / 'evaluation'
            manifest = target / 'manifests' / 'primary_unseen_layout_ids.json'
            publish(target, {'status': 'frozen'}, {'primary_unseen_layout_ids': ['demo']}, {})
            with self.assertRaisesRegex(ValueError, 'new output directory'):
                publish(target, {'status': 'frozen'}, {'primary_unseen_layout_ids': []}, {})
            self.assertEqual(json.loads(manifest.read_bytes()), ['demo'])

    def test_visual_candidates_need_matching_ocr_and_all_pages(self):
        pairs = duplicate_pairs({
            'a': Fingerprint('pixels', (0, 0), 'text'),
            'b': Fingerprint('pixels', (0, 0), None),
            'c': Fingerprint('different', (0b1111, 0), 'text'),
            'd': Fingerprint('changed', (0, 0b11111), 'text'),
            'e': Fingerprint('one-page', (0,), 'text'),
            'f': Fingerprint('other-text', (0, 0), 'different'),
        })
        self.assertEqual(pairs, {
            ('a', 'b'): 'rendered_identical',
            ('a', 'c'): 'perceptual_and_ocr_match',
        })

    def test_primary_excludes_connected_layouts_duplicates_and_missing_ids(self):
        def invoice(cluster_id, filename=None, document_type='tax_invoice'):
            return {
                'cluster_id': cluster_id, 'source': 'fixture', 'original_filename': filename,
                'language': 'eng', 'document_type': document_type,
            }

        metadata = {
            'fit': invoice(1, 'linked.pdf'),
            'tune': invoice(2),
            'bridge': invoice(3, 'linked.pdf', 'receipt'),
            'familiar': invoice(3),
            'tuning_match': invoice(2),
            'unseen': invoice(4),
            'copy': invoice(5),
            'copied': invoice(6),
            'unknown': invoice(None),
        }
        results = evaluation_sets(
            {'fit'}, {'tune'}, set(metadata) - {'fit', 'tune'}, metadata,
            {('copy', 'copied'): 'rendered_identical'},
        )
        self.assertEqual(results['primary_unseen_layout_ids'], ['unseen'])
        self.assertEqual(results['secondary_familiar_layout_ids'], ['familiar', 'tuning_match'])
        self.assertEqual(results['duplicate_reserved_ids'], ['copied', 'copy'])
        self.assertEqual(results['unknown_layout_reserved_ids'], ['unknown'])
