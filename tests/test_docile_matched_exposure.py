"""Small synthetic checks. No private DocILE inputs or model weights required."""
import unittest

from tools.docile_matched_exposure import FEATURES, cohorts, match, measure, sample_pairs, summarize
from tools.docile_matched_run import bootstrap


class ExposureTests(unittest.TestCase):
    def test_bootstrap_resamples_whole_layouts_and_pools_counts(self):
        # Only one cluster, so every resample must retain both invoices.
        counts = {'frozen': {'a': [0, 1, 1], 'b': [9, 0, 0]},
                  'control': {'a': [1, 0, 0], 'b': [9, 0, 0]},
                  'treatment': {'a': [1, 0, 0], 'b': [9, 0, 0]}}
        intervals = bootstrap(counts, {'a': 0, 'b': 0}, ['a', 'b'])
        self.assertEqual(intervals, {'frozen': [10., 10.], 'control': [0., 0.]})

    def test_split_excludes_transitive_links_and_reviewed_layouts(self):
        rows = [('train', 1, 'a'), ('bridge', 1, 'b'), ('linked', 2, 'b'), ('relative', 2, 'c'),
                ('seen', 3, 'd'), ('sibling', 3, 'e'), ('clean', 4, 'f')]
        records = {i: {'metadata': {'cluster_id': c, 'original_filename': f, 'source': 's'}}
                   for i, c, f in rows}
        zero, strict = cohorts(records, {'train'}, set(records) - {'train'}, {'seen'})
        self.assertEqual(zero, {'linked', 'relative', 'seen', 'sibling', 'clean'})
        self.assertEqual(strict, {'clean'})
        with self.assertRaises(ValueError):
            cohorts(records, {'train'}, set(records), set())

    def test_match_without_replacement_within_layout(self):
        def page(i, n):
            return dict(document_id=i, **dict.fromkeys(FEATURES, n))
        left = {2: [page('a', 10), page('b', 1), page('c', 5)], 3: [page('d', 1)]}
        right = {2: [page('j', 1), page('k', 10)], 4: [page('l', 5)]}
        pairs = match(left, right)
        self.assertEqual(pairs, match(left, right))
        self.assertEqual({(p['control']['document_id'], p['treatment']['document_id']) for p in pairs},
                         {('a', 'k'), ('b', 'j')})

    def test_probe_selects_distinct_layouts_and_gates(self):
        pairs = [{'cluster': n // 2} for n in range(100)]
        rows = sample_pairs(pairs)
        self.assertEqual(len({r['cluster'] for r in rows}), 20)
        for n, row in enumerate(rows):
            for arm, loss in [('control', .000001), ('treatment', .001)]:
                row[arm] = dict(loss=loss, valid_loss=loss, description_loss=loss, boundary_loss=loss,
                                hardness=int(arm == 'treatment' and n < 5))
        self.assertTrue(all(summarize(rows, pairs)['checks'].values()))
        rows[0]['treatment']['hardness'] = 0
        self.assertFalse(summarize(rows, pairs)['checks']['errors'])
        self.assertFalse(summarize(rows, pairs[:99])['checks']['pairs'])
        with self.assertRaises(ValueError):
            sample_pairs(pairs[:30])

    def test_padding_does_not_skew_valid_loss(self):
        import torch
        labels = {'B-line_item_description': 0, 'I-line_item_description': 1, 'B-LI': 2, 'E-LI': 3}
        target = torch.tensor([[[True, False, True, False], [False] * 4]])
        valid = torch.tensor([[True, False]])
        logits = torch.tensor([[[2., -2., 2., -2.], [20.] * 4]])
        result = measure(logits, target, valid, labels)
        self.assertEqual(result['hardness'], 0)
        self.assertAlmostEqual(result['valid_loss'], .126928, places=5)
        self.assertGreater(result['loss'], result['valid_loss'])
        logits[0, 0, 0] = -1.
        self.assertEqual(measure(logits, target, valid, labels)['missing_description_tokens'], 1)
