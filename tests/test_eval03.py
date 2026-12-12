import unittest

from research.evaluation.analyze_eval03 import checked_pairs, interpolated_percentile, paired_interval


def counts(tp, fp, fn):
    return {'TP': tp, 'FP': fp, 'FN': fn}


class PairedUncertaintyTests(unittest.TestCase):
    def test_identical_methods_keep_a_zero_difference_under_every_resample(self):
        rules = {'b': counts(2, 50, 1), 'a': counts(7, 0, 1)}
        model = dict(reversed(list(rules.items())))
        result = paired_interval(checked_pairs(rules, model), {
            'seed': 20261208, 'paired_document_resamples': 100, 'confidence': 0.95,
        })
        self.assertEqual(result['interval_percentage_points'], [0.0, 0.0])
        self.assertEqual(result['observed_percentage_points'], 0.0)
        self.assertEqual(result['documents'], 2)

    def test_sums_fields_before_taking_f1_and_preserves_pairing(self):
        rules = {'a': counts(1, 0, 0), 'b': counts(0, 0, 9)}
        model = {'b': counts(9, 0, 0), 'a': counts(0, 0, 1)}
        settings = {'seed': 20261208, 'paired_document_resamples': 1000, 'confidence': 0.95}
        result = paired_interval(checked_pairs(rules, model), settings)
        self.assertAlmostEqual(result['rules_f1'], 2 / 11)
        self.assertAlmostEqual(result['layoutlmv3_f1'], 18 / 19)
        self.assertAlmostEqual(result['observed_percentage_points'], 100 * (18 / 19 - 2 / 11))
        self.assertEqual(result['interval_percentage_points'], [-100.0, 100.0])
        self.assertEqual(result, paired_interval(checked_pairs(dict(reversed(list(rules.items()))), model), settings))

    def test_rejects_missing_mismatched_and_invalid_invoice_counts(self):
        rules = {'a': counts(1, 0, 0)}
        for model in (
            {'b': counts(1, 0, 0)}, {'a': counts(1, 0, 1)}, {'a': counts(1, -1, 0)},
        ):
            with self.subTest(model=model), self.assertRaises(ValueError):
                checked_pairs(rules, model)

    def test_percentiles_interpolate_between_adjacent_replicates(self):
        self.assertAlmostEqual(interpolated_percentile([0, 10, 20, 30], 0.025), 0.75)
        self.assertAlmostEqual(interpolated_percentile([0, 10, 20, 30], 0.975), 29.25)


if __name__ == '__main__':
    unittest.main()
