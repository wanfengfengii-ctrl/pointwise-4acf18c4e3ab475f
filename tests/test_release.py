from tests.support import ServiceCase, equal_text_segments, segment


class ReleaseTests(ServiceCase):
    def test_preview_encloses_gap_and_freezes(self):
        self.add_track()
        expected = {'segment_ids': ['A', 'B'], 'text': '好\n好', 'start_ms': 0,
                    'end_ms': 900, 'duration_ms': 900}
        preview = self.ok('preview', film_id=self.film, groups=[['A', 'B']])
        self.assertEqual(preview['groups'], [expected])
        published = self.publish([['A', 'B']])
        self.assertEqual(published['units'], [{'unit_id': 1, **expected}])
        edited = self.ok('preview', film_id=self.film, groups=[['B'], ['A']])
        self.assertEqual([group['segment_ids'] for group in edited['groups']], [['B'], ['A']])
        page = self.open_page(published['edition'])
        self.assertEqual(page['units'], [{'unit_id': 1, **expected}])

    def test_windows_with_gap_touching_endpoints_and_overlap(self):
        self.add_track(*equal_text_segments(), segment('C', 400, 500, '接续'),
                       segment('D', 350, 700, '重叠'))
        cases = [
            ([['A', 'B'], ['C'], ['D']], (0, 900, 900), '好\n好'),
            ([['A', 'C'], ['B'], ['D']], (0, 500, 500), '好\n接续'),
            ([['B', 'D'], ['A'], ['C']], (350, 900, 550), '好\n重叠'),
        ]
        for groups, (start, end, duration), text in cases:
            with self.subTest(groups=groups):
                expected = {'segment_ids': groups[0], 'text': text,
                            'start_ms': start, 'end_ms': end, 'duration_ms': duration}
                preview = self.ok('preview', film_id=self.film, groups=groups)
                self.assertEqual(preview['groups'][0], expected)
                self.assertEqual(self.publish(groups)['units'][0], {'unit_id': 1, **expected})

    def test_historical_read_preserves_released_members_and_text(self):
        self.add_track(segment('A', 0, 400, '请看'), segment('B', 500, 900, '这里'))
        self.publish([['B', 'A']])
        self.publish([['A'], ['B']])
        old_unit = {'unit_id': 1, 'segment_ids': ['B', 'A'], 'text': '这里\n请看',
                    'start_ms': 0, 'end_ms': 900, 'duration_ms': 900}
        self.assertEqual(self.open_page(1)['units'], [old_unit])
        self.assertEqual(self.coverage(1)['units'], [
            {**old_unit, 'coverage': 'none', 'marked_segments': []}
        ])
        self.assertEqual([unit['text'] for unit in self.open_page(2)['units']], ['请看', '这里'])

    def test_zero_duration_rejects_entire_import(self):
        self.error(400, 'invalid_time_range', 'import', film_id=self.film,
                   segments=[segment('A', 0, 400), segment('B', 500, 500)])
        self.error(404, 'unknown_track', 'preview', film_id=self.film, groups=[['A']])
        self.assertEqual(self.add_track()['segment_ids'], ['A', 'B'])
        self.assertEqual(self.publish([['A', 'B']])['edition'], 1)

    def test_duplicate_ids_reject_entire_batch(self):
        duplicate = [segment('A', 0, 400), segment('A', 500, 900)]
        self.error(409, 'duplicate_segment', 'import', film_id=self.film, segments=duplicate)
        first, second = equal_text_segments()
        self.add_track(first)
        self.error(409, 'duplicate_segment', 'import', film_id=self.film,
                   segments=[second, first])
        self.assertEqual(self.add_track(second)['segment_ids'], ['B'])
        published = self.publish([['A'], ['B']])
        self.assertEqual([unit['segment_ids'] for unit in published['units']], [['A'], ['B']])

    def test_bad_partition_keeps_old_release(self):
        self.add_track()
        original = self.publish([['A'], ['B']])
        self.error(400, 'invalid_grouping', 'publish', film_id=self.film, groups=[['A'], ['A']])
        self.assertEqual(self.open_page(original['edition'])['units'], original['units'])
        self.error(404, 'unknown_edition', 'coverage', film_id=self.film, edition=2)

    def test_invalid_partitions_rejected_at_both_entries(self):
        self.add_track()
        for groups in ([], [[], ['A', 'B']], [['A'], ['A']], [['A']], [['A', 'C']]):
            for operation in ('preview', 'publish'):
                with self.subTest(groups=groups, operation=operation):
                    self.error(400, 'invalid_grouping', operation, film_id=self.film, groups=groups)
        self.assertEqual(self.publish([['A', 'B']])['edition'], 1)

    def test_next_edition_follows_successful_publications(self):
        self.add_track()
        self.assertEqual(self.publish([['A'], ['B']])['edition'], 1)
        self.error(400, 'invalid_grouping', 'publish', film_id=self.film, groups=[['B']])
        self.assertEqual(self.publish([['B'], ['A']])['edition'], 2)
        self.assertEqual([unit['segment_ids'] for unit in self.open_page(1)['units']], [['A'], ['B']])
        self.assertEqual([unit['segment_ids'] for unit in self.open_page(2)['units']], [['B'], ['A']])
