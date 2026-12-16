"""Synthetic comparisons and a simulated HTTP ZIP. No network or model weights needed."""
from dataclasses import dataclass
from io import BytesIO
from itertools import product
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile, ZIP_DEFLATED

from tools.download_docile_roberta_predictions import MEMBER, RemoteZip, SafeError, read_member
from tools.docile_roberta_comparison import document_oracle, f1, summarize, transfer_labels


class RangeServer:
    def __init__(self):
        buf = BytesIO()
        with ZipFile(buf, 'w') as z:
            z.writestr('weights.bin', bytes(100000))
            z.writestr(MEMBER, b'prediction payload', compress_type=ZIP_DEFLATED)
        self.payload = buf.getvalue()
        self.status = 206

    def open(self, request, timeout):
        n = len(self.payload)
        if request.get_method() == 'HEAD':
            reply = BytesIO()
            reply.headers = {'Content-Length': str(n), 'ETag': 'v1'}
        else:
            start, end = map(int, request.get_header('Range')[6:].split('-'))
            reply = BytesIO(self.payload[start:end + 1])
            reply.status = self.status
            reply.headers = {'Content-Range': f'bytes {start}-{end}/{n}'}
        return reply


@dataclass
class Value:
    fieldtype: str
    line_item_id: int
    bbox: int
    page: int = 0


class Centers:
    def get_covered_pccs(self, box, page):
        return {box} if box else set()


class RoBERTaTests(TestCase):
    def test_download_only_member(self):
        with patch('tools.download_docile_roberta_predictions.build_opener', return_value=RangeServer()):
            remote = RemoteZip('synthetic')
            self.assertEqual(read_member(remote), b'prediction payload')
            self.assertLess(remote.transferred, 2000)

    def test_server_ignoring_range_fails_closed(self):
        server = RangeServer()
        server.status = 200
        with patch('tools.download_docile_roberta_predictions.build_opener', return_value=server):
            with self.assertRaises(SafeError):
                read_member(RemoteZip('synthetic'))

    def test_no_transfer_from_ambiguous_region_or_different_page(self):
        gross, net = 'line_item_amount_gross', 'line_item_amount_net'
        a = [Value(gross, 1, 7)]
        r = Value(net, 23, 7)
        for b in ([r, Value(gross, 23, 7)], [Value(net, 23, 7, 1)], [Value(net, 23, 0)]):
            self.assertEqual(transfer_labels(a, b, Centers()), a)
        self.assertEqual(transfer_labels(a, [r], Centers()), [Value(net, 1, 7)])
        self.assertEqual(a[0].fieldtype, gross)
        a.append(Value(net, 1, 8))
        self.assertEqual(transfer_labels(a, [r], Centers()), a)

    def test_document_oracle_matches_exhaustive_selection(self):
        pairs = [([5, 0, 5], [8, 8, 2]), ([10, 0, 0], [1, 0, 9]), ([0, 4, 0], [0, 0, 0])]
        best = max(f1(*map(sum, zip(*selection))) for selection in product(*pairs))
        self.assertAlmostEqual(document_oracle(pairs)['f1'], best)

    def test_union_reports_overlap_without_double_counting(self):
        row = dict(layout=[3, 2, 4], roberta=[4, 0, 3], transfer=[3, 2, 4],
                   shared_fp_locations=0, label_edits=0, transfer_gained=0, transfer_lost=0,
                   by_field={'f': dict(both=2, layout_only=1, roberta_only=2, neither=2)})
        result = summarize({'a': row}, ['a'])
        self.assertEqual(result['gold_union']['matched'], 5)
        self.assertAlmostEqual(result['gold_union']['ideal_add_only_f1'], 10 / 14)
