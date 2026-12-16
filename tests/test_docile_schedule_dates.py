"""Synthetic schedule checks use only normalized OCR and predictions."""
import unittest
from copy import deepcopy

from tools.docile_schedule_dates import DATE, filter_dates, schedule_markers


def word(text, x, y, width=.07):
    return {'value': text, 'geometry': [[x, y - .005], [x + width, y + .005]]}


def page(*extra, entries=(.60, .65, .70), total=.50):
    words = [word('INVOICE', .1, total), word('Total:', .2, total)]
    for y in entries:
        words.extend([word('10/7/2020', .1, y), word('9:30:00AM', .2, y)])
    return {'blocks': [{'lines': [{'words': words + list(extra)}]}]}


def field(x=.1, y=.6, **attrs):
    return {'fieldtype': DATE, 'page': 0, 'line_item_id': 0,
            'bbox': [x, y - .005, x + .07, y + .005], **attrs}


class ScheduleTests(unittest.TestCase):
    def test_only_matching_dates_are_removed(self):
        original = [field(), field(.5), field(y=.4), field(fieldtype='line_item_quantity'),
                    field(page=1), field(use_only_for_ap=True), field(y=.65, line_item_id=17)]
        before = deepcopy(original)
        kept, removed = filter_dates(original, [schedule_markers(page()), schedule_markers(page(entries=()))])
        self.assertEqual(removed, [0, 6])
        self.assertEqual(kept, before[1:6])
        self.assertEqual(original, before)
        self.assertEqual(filter_dates(kept, [schedule_markers(page()), ([], 'no_times')]), (kept, []))

    def test_price_on_any_entry_protects_the_whole_page(self):
        for text in ('14.12', '$84.72', '1.234,56', '(12.00)'):
            with self.subTest(text=text):
                markers = schedule_markers(page(word(text, .75, .65)))
                self.assertEqual(markers[1], 'protected_by_price')
                self.assertEqual(filter_dates([field()], [markers]), ([field()], []))
        self.assertEqual(schedule_markers(page(word('100.00', .7, .5)))[1], 'schedule')

    def test_three_distinct_entries_below_total_are_required(self):
        for p in (page(total=.62), page(entries=(.6, .6, .7)), page(entries=(.6, .7))):
            self.assertEqual(schedule_markers(p)[1], 'too_few_entries')
        p = page()
        p['blocks'][0]['lines'][0]['words'].pop(0)
        self.assertEqual(schedule_markers(p)[1], 'no_total')

    def test_clock_must_follow_the_date_on_same_line_and_nearby(self):
        for t in (word('12:21:00', .01, .7), word('12:21:00', .6, .7),
                  word('12:21:00', .2, .75), word('28:59:60', .2, .7)):
            p = page(word('10-07-20', .1, .7), t, entries=(.6, .65))
            self.assertEqual(schedule_markers(p)[1], 'too_few_entries')

    def test_one_box_can_cover_multiple_dates(self):
        merged = field(bbox=[.1, .59, .18, .66])
        self.assertEqual(filter_dates([merged], [schedule_markers(page())]), ([], [0]))
