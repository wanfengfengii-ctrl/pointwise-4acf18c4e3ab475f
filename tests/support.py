import json
import tempfile
import unittest
from contextlib import ExitStack, closing, contextmanager
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread

from closeout.service import serve


def segment(segment_id, start_ms, end_ms, text='好'):
    return {'segment_id': segment_id, 'text': text, 'start_ms': start_ms, 'end_ms': end_ms}


def equal_text_segments():
    return [segment('A', 0, 400), segment('B', 500, 900)]


def marked(segment_id, mark):
    return {'segment_id': segment_id, 'mark': mark}


@contextmanager
def running_service(database):
    with serve(database) as server:
        worker = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02})
        worker.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            worker.join()


class ServiceCase(unittest.TestCase):
    film = 'short'

    def setUp(self):
        temporary = self.enterContext(tempfile.TemporaryDirectory(prefix='subtitle-test-'))
        self.database = Path(temporary) / 'review.sqlite3'
        self.server = self.enterContext(ExitStack())
        self.restart()

    def restart(self):
        self.server.close()
        self.port = self.server.enter_context(running_service(self.database))

    def raw(self, path, body, method='POST', content_type='application/json'):
        with closing(HTTPConnection('127.0.0.1', self.port, timeout=5)) as client:
            client.request(method, '/' + path, body, {'Content-Type': content_type})
            response = client.getresponse()
            return response.status, json.loads(response.read())

    def request(self, path, **body):
        return self.raw(path, json.dumps(body, ensure_ascii=False).encode('utf-8'))

    def ok(self, path, **body):
        status, result = self.request(path, **body)
        self.assertEqual(status, 200, result)
        return result

    def error(self, expected_status, code, path, **body):
        status, result = self.request(path, **body)
        self.assertEqual(status, expected_status, result)
        self.assertEqual(result['error']['code'], code)
        return result

    def add_track(self, *segments):
        return self.ok('import', film_id=self.film, segments=list(segments or equal_text_segments()))

    def publish(self, groups):
        return self.ok('publish', film_id=self.film, groups=groups)

    def open_page(self, edition):
        return self.ok('open', film_id=self.film, edition=edition)

    def submit(self, page, unit_ids, mark, request_id):
        return self.ok('submit', page_id=page['page_id'], unit_ids=unit_ids,
                       mark=mark, request_id=request_id)

    def coverage(self, edition):
        return self.ok('coverage', film_id=self.film, edition=edition)

    def seal(self, request_id):
        return self.ok('seal', film_id=self.film, request_id=request_id)

    def lookup(self, request_id):
        return self.ok('lookup', film_id=self.film, request_id=request_id)
