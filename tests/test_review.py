import json

from tests.support import ServiceCase, marked, segment


class ReviewTests(ServiceCase):
    def test_single_segment_submission_and_replay(self):
        self.add_track(segment('A', 0, 400))
        edition = self.publish([['A']])['edition']
        page = self.open_page(edition)
        result = self.submit(page, [1], '确认', 'first')
        cutoff = self.open_page(edition)['cutoff']
        self.assertGreater(cutoff, page['cutoff'])
        self.assertEqual(result['segment_ids'], ['A'])
        self.assertEqual(result['changed_segment_ids'], ['A'])
        self.assertEqual(self.submit(page, [1], '确认', 'first'), result)
        self.assertEqual(self.open_page(edition)['cutoff'], cutoff)
        self.assertEqual(self.coverage(edition)['units'][0]['marked_segments'], [marked('A', '确认')])

    def test_same_value_has_receipt_and_leaves_cutoff(self):
        self.add_track()
        self.publish([['A'], ['B']])
        self.submit(self.open_page(1), [1], '确认', 'initial')
        page = self.open_page(1)
        other_page = self.open_page(1)
        noop = self.submit(page, [1], '确认', 'same')
        self.assertEqual(noop['segment_ids'], ['A'])
        self.assertEqual(noop['changed_segment_ids'], [])
        self.assertEqual(self.lookup('same'), noop)
        self.assertEqual(self.open_page(1)['cutoff'], page['cutoff'])
        self.assertEqual(self.submit(other_page, [1], '待复核', 'later')['changed_segment_ids'], ['A'])

    def test_invalid_unit_rejects_whole_selection(self):
        self.add_track()
        self.publish([['A'], ['B']])
        page = self.open_page(1)
        for unit_ids in ([1, 999], [1, True], []):
            with self.subTest(unit_ids=unit_ids):
                self.error(400, 'invalid_unit', 'submit', page_id=page['page_id'],
                           unit_ids=unit_ids, mark='确认', request_id='rejected')
        self.assertEqual([unit['coverage'] for unit in self.coverage(1)['units']], ['none', 'none'])
        self.error(404, 'unknown_request', 'lookup', film_id=self.film, request_id='rejected')
        self.assertEqual(self.open_page(1)['cutoff'], page['cutoff'])

    def test_old_split_page_marks_only_its_segment(self):
        self.add_track()
        self.publish([['A'], ['B']])
        old_page = self.open_page(1)
        self.publish([['A', 'B']])
        self.publish([['B'], ['A']])
        self.assertEqual(self.submit(old_page, [1], '待复核', 'only-a')['segment_ids'], ['A'])
        merged = self.coverage(2)['units'][0]
        self.assertEqual(merged['segment_ids'], ['A', 'B'])
        self.assertEqual(merged['coverage'], 'partial')
        self.assertEqual(merged['marked_segments'], [marked('A', '待复核')])
        back = self.coverage(3)['units']
        self.assertEqual([(unit['segment_ids'], unit['coverage'], unit['marked_segments']) for unit in back],
                         [(['B'], 'none', []), (['A'], 'all', [marked('A', '待复核')])])

    def test_frozen_membership_orders_readback(self):
        self.add_track()
        self.publish([['A'], ['B']])
        self.publish([['B', 'A']])
        self.publish([['B'], ['A']])
        self.assertEqual(self.open_page(2)['units'][0]['segment_ids'], ['B', 'A'])
        self.submit(self.open_page(1), [1], '待复核', 'a')
        self.submit(self.open_page(3), [1], '确认', 'b')
        self.assertEqual(self.coverage(2)['units'][0]['marked_segments'],
                         [marked('B', '确认'), marked('A', '待复核')])
        self.assertEqual([unit['marked_segments'] for unit in self.coverage(1)['units']],
                         [[marked('A', '待复核')], [marked('B', '确认')]])

    def test_merged_submission_marks_all_frozen_members(self):
        self.add_track()
        self.publish([['B', 'A']])
        page = self.open_page(1)
        self.publish([['A'], ['B']])
        result = self.submit(page, [1, 1], '确认', 'both')
        self.assertEqual(result['segment_ids'], ['B', 'A'])
        self.assertEqual(result['changed_segment_ids'], ['B', 'A'])
        merged = self.coverage(1)['units'][0]
        self.assertEqual(merged['coverage'], 'all')
        self.assertEqual(merged['marked_segments'], [marked('B', '确认'), marked('A', '确认')])
        self.assertEqual([unit['marked_segments'] for unit in self.coverage(2)['units']],
                         [[marked('A', '确认')], [marked('B', '确认')]])

    def test_changed_back_conflicts_with_merged_page_only(self):
        self.add_track()
        self.publish([['A'], ['B']])
        self.publish([['A', 'B']])
        self.publish([['B'], ['A']])
        self.submit(self.open_page(1), [1], '待复核', 'initial-a')
        stale_ab = self.open_page(2)
        independent_b = self.open_page(3)
        self.assertEqual(stale_ab['cutoff'], independent_b['cutoff'])
        self.submit(self.open_page(3), [2], '确认', 'change-a')
        self.submit(self.open_page(3), [2], '待复核', 'restore-a')
        status, rejected = self.request('submit', page_id=stale_ab['page_id'], unit_ids=[1],
                                        mark='确认', request_id='stale-ab')
        self.assertEqual(status, 409, rejected)
        self.assertEqual(rejected['error']['code'], 'review_conflict')
        split = self.coverage(3)['units']
        self.assertEqual([unit['marked_segments'] for unit in split], [[], [marked('A', '待复核')]])
        b = self.submit(independent_b, [1], '确认', 'independent-b')
        self.assertEqual(b['segment_ids'], ['B'])
        self.assertEqual(b['changed_segment_ids'], ['B'])
        evidence = {
            'case_id': 'v6',
            'input': {'original_segments': ['A', 'B'], 'editions': [[['A'], ['B']],
                      [['A', 'B']], [['B'], ['A']]], 'a_marks': ['待复核', '确认', '待复核'],
                      'old_merged_selection': [1], 'old_independent_b_selection': [1]},
            'expected': {'status': 409, 'code': 'review_conflict'},
            'actual': {'status': status, 'code': rejected['error']['code']},
            'downstream_expected': {'split_marks': [[], [{'segment_id': 'A', 'mark': '待复核'}]],
                                    'b_submission': ['B']},
            'downstream_actual': {'split_marks': [unit['marked_segments'] for unit in split],
                                  'b_submission': b['segment_ids']},
            'code_paths': ['release/reader.py', 'review/pages.py', 'review/selection.py',
                           'review/changes.py', 'review/conflicts.py', 'review/submit.py',
                           'review/coverage.py'],
            'oracle': '按请求顺序手算，开页后两次变化均只触及 A，AB 相交而 B 独立',
        }
        print('POINTWISE_SCENARIO ' + json.dumps(evidence, ensure_ascii=False))

    def test_conflict_does_not_write_unmodified_prefix(self):
        self.add_track()
        self.publish([['B', 'A']])
        self.publish([['A'], ['B']])
        stale_ab = self.open_page(1)
        independent_b = self.open_page(2)
        self.submit(self.open_page(2), [1], '确认', 'new-a')
        self.error(409, 'review_conflict', 'submit', page_id=stale_ab['page_id'],
                   unit_ids=[1], mark='确认', request_id='rejected-ab')
        self.assertEqual(self.coverage(2)['units'][1]['marked_segments'], [])
        self.error(404, 'unknown_request', 'lookup', film_id=self.film, request_id='rejected-ab')
        self.assertEqual(self.submit(independent_b, [2], '确认', 'old-b')['changed_segment_ids'], ['B'])
