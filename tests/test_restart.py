from closeout.service import initialize_database
from tests.support import ServiceCase, marked, segment


class RestartTests(ServiceCase):
    def test_repeated_initialization_preserves_user_material_and_original_numbers(self):
        self.film = '用户片次'
        self.add_track(segment('u-1', -100, 0, '先看窗边'), segment('u-2', 0, 300, '再看门口'))
        self.publish([['u-2', 'u-1']])
        user_page = self.open_page(1)
        original = self.submit(user_page, [1], '校对完毕', 'user-review')
        archive = self.seal('user-seal')
        self.ok('import', film_id='another', segments=[segment('u-1', 7, 42, '另一条轨')])
        self.ok('publish', film_id='another', groups=[['u-1']])

        self.server.close()
        initialize_database(self.database)
        initialize_database(self.database)
        self.restart()

        self.assertEqual(self.lookup('user-review'), original)
        self.assertEqual(self.lookup('user-seal'), archive)
        self.assertEqual(self.submit(user_page, [1], '校对完毕', 'user-review'), original)
        self.assertEqual(self.coverage(1)['units'][0]['marked_segments'],
                         [marked('u-2', '校对完毕'), marked('u-1', '校对完毕')])
        historical = self.open_page(1)['units'][0]
        self.assertEqual(historical['text'], '再看门口\n先看窗边')
        self.assertEqual((historical['start_ms'], historical['end_ms'], historical['duration_ms']),
                         (-100, 300, 400))
        another = self.ok('coverage', film_id='another', edition=1)
        self.assertEqual(another['units'][0]['text'], '另一条轨')
        self.assertEqual(another['units'][0]['coverage'], 'none')
        self.error(404, 'unknown_request', 'lookup', film_id='another', request_id='user-review')
