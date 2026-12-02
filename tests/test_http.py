from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from tests.support import ServiceCase, marked, segment


class HttpTests(ServiceCase):
    def test_http_contract_and_exact_time_fields(self):
        status, result = self.raw('open', '{')
        self.assertEqual((status, result['error']['code']), (400, 'invalid_request'))
        status, result = self.raw('open', '{}', content_type='text/plain')
        self.assertEqual((status, result['error']['code']), (400, 'invalid_request'))
        self.error(404, 'unknown_route', 'unregistered')
        self.error(404, 'unknown_edition', 'open', film_id=self.film, edition=1)
        self.error(404, 'unknown_page', 'submit', page_id=1, unit_ids=[1], mark='确认', request_id='lost')
        self.error(400, 'invalid_time_range', 'import', film_id=self.film,
                   segments=[segment('A', False, 400)])
        start = 2**63
        self.add_track(segment('A', start, start + 7, '边界'))
        self.publish([['A']])
        unit = self.open_page(1)['units'][0]
        self.assertEqual((unit['start_ms'], unit['end_ms'], unit['duration_ms']),
                         (start, start + 7, 7))
        self.error(400, 'invalid_request', 'open', film_id=self.film, edition=True)
        self.error(404, 'unknown_edition', 'open', film_id=self.film, edition=2**63)

    def test_submit_and_seal_observe_a_single_write_order(self):
        self.add_track()
        self.publish([['A', 'B']])
        page = self.open_page(1)
        barrier = Barrier(2, timeout=5)

        def submit():
            barrier.wait()
            return self.request('submit', page_id=page['page_id'], unit_ids=[1],
                                mark='确认', request_id='review')

        def seal():
            barrier.wait()
            return self.request('seal', film_id=self.film, request_id='close')

        with ThreadPoolExecutor(max_workers=2) as pool:
            reviewing = pool.submit(submit)
            closing = pool.submit(seal)
            submission_status, submission = reviewing.result()
            archive_status, archive = closing.result()
        self.assertEqual(archive_status, 200, archive)
        unit = archive['units'][0]
        if submission_status == 200:
            self.assertEqual(submission['changed_segment_ids'], ['A', 'B'])
            self.assertEqual(unit['marked_segments'], [marked('A', '确认'), marked('B', '确认')])
            self.assertEqual(unit['coverage'], 'all')
            self.assertEqual(self.lookup('review'), submission)
        else:
            self.assertEqual((submission_status, submission['error']['code']), (409, 'film_sealed'))
            self.assertEqual(unit['marked_segments'], [])
            self.assertEqual(unit['coverage'], 'none')
            self.error(404, 'unknown_request', 'lookup', film_id=self.film, request_id='review')
        self.assertEqual(self.lookup('close'), archive)
        self.assertEqual(self.coverage(1)['units'], archive['units'])
