from tests.support import ServiceCase, marked


class CloseoutTests(ServiceCase):
    def test_fixed_results_can_be_read_after_restart(self):
        self.add_track()
        self.publish([['A', 'B']])
        submit = self.submit(self.open_page(1), [1], '确认', 'submit-ab')
        sealed = self.seal('seal')
        self.assertEqual(sealed['edition'], 1)
        self.assertEqual(sealed['units'][0]['segment_ids'], ['A', 'B'])
        self.assertEqual(sealed['units'][0]['marked_segments'], [marked('A', '确认'), marked('B', '确认')])
        self.restart()
        self.assertEqual(self.lookup('submit-ab'), submit)
        self.assertEqual(self.lookup('seal'), sealed)
        self.assertEqual(self.seal('seal'), sealed)

    def test_seal_uses_latest_edition_even_if_review_used_another(self):
        self.add_track()
        self.publish([['A', 'B']])
        submit = self.submit(self.open_page(1), [1], '确认', 'from-first')
        self.publish([['B'], ['A']])
        frozen = self.seal('cut')
        self.assertEqual(frozen['edition'], 2)
        self.assertEqual([unit['segment_ids'] for unit in frozen['units']], [['B'], ['A']])
        self.assertEqual([unit['marked_segments'] for unit in frozen['units']],
                         [[marked('B', '确认')], [marked('A', '确认')]])
        self.publish([['B', 'A']])
        self.restart()
        self.assertEqual(self.lookup('from-first'), submit)
        self.assertEqual(self.lookup('cut'), frozen)
        self.assertEqual(self.seal('copy'), {**frozen, 'request_id': 'copy'})

    def test_no_edition_cannot_be_sealed(self):
        self.add_track()
        self.error(409, 'no_edition', 'seal', film_id=self.film, request_id='seal-later')
        self.error(404, 'unknown_request', 'lookup', film_id=self.film, request_id='seal-later')
        self.publish([['A', 'B']])
        self.assertEqual(self.seal('seal-later')['edition'], 1)

    def test_unknown_request_is_not_found(self):
        self.add_track()
        self.publish([['A'], ['B']])
        self.seal('known')
        self.error(404, 'unknown_request', 'lookup', film_id=self.film, request_id='unknown')

    def test_sealed_film_rejects_new_request_and_conflicting_reuse(self):
        self.add_track()
        self.publish([['A'], ['B']])
        page = self.open_page(1)
        original = self.submit(page, [1], '确认', 'original')
        sealed = self.seal('seal')
        self.error(409, 'film_sealed', 'submit', page_id=page['page_id'],
                   unit_ids=[2], mark='待复核', request_id='new')
        self.error(409, 'request_number_conflict', 'submit', page_id=page['page_id'],
                   unit_ids=[1], mark='待复核', request_id='original')
        self.error(409, 'request_number_conflict', 'seal', film_id=self.film, request_id='original')
        self.error(404, 'unknown_request', 'lookup', film_id=self.film, request_id='new')
        self.assertEqual(self.lookup('original'), original)
        self.assertEqual(self.coverage(1)['units'], sealed['units'])

    def test_same_submission_after_sealing_and_restart(self):
        self.add_track()
        self.publish([['A'], ['B']])
        page = self.open_page(1)
        original = self.submit(page, [2, 1], '确认', 'original')
        self.seal('seal')
        self.restart()
        self.assertEqual(self.ok('submit', request_id='original', mark='确认', unit_ids=[2, 1],
                                 page_id=page['page_id']), original)
        self.error(409, 'request_number_conflict', 'submit', page_id=page['page_id'],
                   unit_ids=[1, 2], mark='确认', request_id='original')
        self.assertEqual(self.lookup('original'), original)
