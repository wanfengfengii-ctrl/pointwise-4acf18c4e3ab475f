import argparse
import json
import logging
import math
import sqlite3
import tempfile
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from closeout.lookup import UnknownRequest, lookup_request
from closeout.receipts import RequestNumberConflict, initialize_receipts
from closeout.seal import NoEditionToSeal, seal_film
from closeout.snapshot import initialize_snapshots
from joint.actions import (
    checkout_proof,
    open_joint_review,
    read_joint_status,
    return_proof,
    submit_joint_claim,
)
from joint.storage import (
    JointInvalidRequest,
    JointReviewConflict,
    PendingJointSeal,
    UnknownJointGroup,
    initialize_joint,
)
from layout.checks import InvalidGrouping
from layout.drafts import InvalidDraft, make_draft
from layout.preview import preview_draft
from release.manifest import initialize_manifests
from release.publish import publish_edition
from release.reader import UnknownEdition
from review.changes import initialize_changes
from review.conflicts import ReviewConflict
from review.coverage import read_coverage
from review.pages import UnknownReviewPage, initialize_pages, open_review
from review.selection import InvalidReviewUnit
from review.submit import FilmSealed, InvalidReviewMark, submit_review
from source.films import UnknownTrack, initialize_films
from source.imports import DuplicateSegment, InvalidSegment, import_track
from source.segments import initialize_segments
from source.timing import InvalidTimeRange


@contextmanager
def _transaction(database: str | Path, write: bool) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(database, isolation_level=None, timeout=5)) as db:
        db.execute('PRAGMA foreign_keys = ON')
        db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        with db:
            yield db


def initialize_database(database: str | Path) -> None:
    with _transaction(database, write=True) as db:
        initialize_films(db)
        initialize_segments(db)
        initialize_manifests(db)
        initialize_pages(db)
        initialize_changes(db)
        initialize_snapshots(db)
        initialize_receipts(db)
        initialize_joint(db)


def _preview(db: sqlite3.Connection, film_id: str, groups: object) -> dict:
    draft = make_draft(film_id, groups)
    return {'film_id': film_id, 'groups': [group.as_dict() for group in preview_draft(db, draft)]}


@dataclass(frozen=True)
class _Route:
    action: Callable[..., dict]
    fields: tuple[str, ...]
    write: bool


_ROUTES = {
    '/import': _Route(import_track, ('film_id', 'segments'), True),
    '/preview': _Route(_preview, ('film_id', 'groups'), False),
    '/publish': _Route(publish_edition, ('film_id', 'groups'), True),
    '/open': _Route(open_review, ('film_id', 'edition'), True),
    '/submit': _Route(submit_review, ('page_id', 'unit_ids', 'mark', 'request_id'), True),
    '/coverage': _Route(read_coverage, ('film_id', 'edition'), False),
    '/seal': _Route(seal_film, ('film_id', 'request_id'), True),
    '/lookup': _Route(lookup_request, ('film_id', 'request_id'), False),
    '/joint-review': _Route(open_joint_review, ('film_id', 'edition', 'request_id'), True),
    '/review-proof': _Route(checkout_proof,
                            ('page_id', 'unit_ids', 'seats', 'request_id'), True),
    '/joint-claim': _Route(submit_joint_claim, ('film_id', 'seat', 'request_id'), True),
    '/review-proof-return': _Route(return_proof,
                                   ('film_id', 'proof_id', 'request_id'), True),
    '/joint-review-status': _Route(read_joint_status, ('film_id',), False),
}


class _BadRequest(ValueError):
    pass


_ERRORS = {
    _BadRequest: (400, 'invalid_request'),
    JointInvalidRequest: (400, 'invalid_request'),
    InvalidSegment: (400, 'invalid_segment'),
    InvalidTimeRange: (400, 'invalid_time_range'),
    InvalidDraft: (400, 'invalid_grouping'),
    InvalidGrouping: (400, 'invalid_grouping'),
    InvalidReviewUnit: (400, 'invalid_unit'),
    InvalidReviewMark: (400, 'invalid_mark'),
    UnknownTrack: (404, 'unknown_track'),
    UnknownEdition: (404, 'unknown_edition'),
    UnknownReviewPage: (404, 'unknown_page'),
    UnknownRequest: (404, 'unknown_request'),
    UnknownJointGroup: (404, 'unknown_joint_review'),
    DuplicateSegment: (409, 'duplicate_segment'),
    ReviewConflict: (409, 'review_conflict'),
    FilmSealed: (409, 'film_sealed'),
    RequestNumberConflict: (409, 'request_number_conflict'),
    NoEditionToSeal: (409, 'no_edition'),
    JointReviewConflict: (409, 'joint_review_conflict'),
}
_BUSINESS_ERRORS = tuple(_ERRORS)


def _request_arguments(route: _Route, body: object) -> dict:
    if not isinstance(body, dict) or body.keys() != set(route.fields):
        raise _BadRequest('须提供以下字段：' + '、'.join(route.fields))
    for field in ('film_id', 'request_id', 'proof_id'):
        if field in body and (not isinstance(body[field], str) or not body[field]):
            raise _BadRequest(f'{field} 须为非空字符串')
    for field in ('edition', 'page_id'):
        if field in body and (type(body[field]) is not int or body[field] < 1):
            raise _BadRequest(f'{field} 须为正整数')
    return body


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('duplicate JSON object key')
    return result


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError('nonfinite JSON number')
    return number


class _Handler(BaseHTTPRequestHandler):
    database: str | Path

    def _reply(self, status: int, result: dict) -> None:
        data = json.dumps(result, allow_nan=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _error(self, status: int, code: str, message: str) -> None:
        self._reply(status, {'error': {'code': code, 'message': message}})

    def _read_json(self) -> object:
        if self.headers.get_content_type() != 'application/json':
            raise _BadRequest('Content-Type 须为 application/json')
        lengths = self.headers.get_all('Content-Length') or []
        if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdecimal():
            raise _BadRequest('须提供有效的 Content-Length')
        try:
            length = int(lengths[0])
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError('incomplete request body')
            result = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_object,
                                parse_float=_finite_float, parse_constant=_finite_float)
            json.dumps(result, ensure_ascii=False, allow_nan=False).encode('utf-8')
        except (ValueError, OverflowError, RecursionError) as exc:
            raise _BadRequest('请求体须为有效 UTF-8 JSON') from exc
        return result

    def do_POST(self) -> None:
        route = _ROUTES.get(self.path)
        if route is None:
            self._error(404, 'unknown_route', '找不到请求入口')
            return
        try:
            arguments = _request_arguments(route, self._read_json())
            with _transaction(self.database, route.write) as db:
                result = route.action(db, **arguments)
        except PendingJointSeal as exc:
            self._reply(202, exc.payload)
            return
        except _BUSINESS_ERRORS as exc:
            status, code = _ERRORS[type(exc)]
            self._error(status, code, str(exc))
            return
        except sqlite3.Error as exc:
            code = getattr(exc, 'sqlite_errorcode', 0) & 255
            if code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                self._error(503, 'database_busy', '数据库繁忙，可按原请求重试')
            else:
                logging.getLogger(__name__).exception('SQLite request failed')
                self._error(500, 'database_error', '数据库请求未完成')
            return
        self._reply(200, result)

    def do_GET(self) -> None:
        self._error(405, 'method_not_allowed', '使用 POST 提交 JSON 请求')

    def log_message(self, format, *args) -> None:
        logging.getLogger(__name__).debug(format, *args)


def serve(database: str | Path, port: int = 0) -> ThreadingHTTPServer:
    """Initialize the file database and bind a server to the IPv4 loopback."""
    initialize_database(database)

    class Handler(_Handler):
        pass

    Handler.database = database
    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def _demo_argument(value: object, results: dict[str, dict]) -> object:
    if isinstance(value, str) and value.startswith('$'):
        name, field = value[1:].split('.', 1)
        return results[name][field]
    return value


def _replay_demo(port: int, track: dict, steps: list[dict]) -> dict[str, dict]:
    results = {}
    for step in steps:
        if 'body' in step:
            body = {field: _demo_argument(value, results) for field, value in step['body'].items()}
        else:
            body = track
        with closing(HTTPConnection('127.0.0.1', port, timeout=5)) as client:
            client.request('POST', '/' + step['op'], json.dumps(body),
                           {'Content-Type': 'application/json'})
            response = client.getresponse()
            result = json.loads(response.read())
        expected_status = step.get('status', 200)
        if response.status != expected_status:
            raise RuntimeError(f"{step['name']} returned {response.status}: {result}")
        if 'error' in step and result['error']['code'] != step['error']:
            raise RuntimeError(f"{step['name']} returned the wrong business error: {result}")
        results[step['name']] = result
        print(json.dumps({'step': step['name'], 'status': response.status, 'result': result},
                         ensure_ascii=False))
    return results


def _demo() -> None:
    samples = Path(__file__).resolve().parents[1] / 'samples'
    track = json.loads((samples / 'subtitles.json').read_text(encoding='utf-8'))
    steps = json.loads((samples / 'rehearsal.json').read_text(encoding='utf-8'))
    with tempfile.TemporaryDirectory(prefix='subtitle-demo-') as directory:
        with serve(Path(directory) / 'demo.sqlite3') as server:
            worker = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05})
            worker.start()
            try:
                results = _replay_demo(server.server_port, track, steps)
            finally:
                server.shutdown()
                worker.join()

    expected = {'segment_ids': ['A', 'B'], 'text': '好\n好', 'start_ms': 0,
                'end_ms': 900, 'duration_ms': 900}
    frozen_expected = {'unit_id': 1, **expected}
    actual = results['preview']['groups'][0]
    frozen_actual = results['merged']['units'][0]
    if actual != expected or frozen_actual != frozen_expected:
        raise RuntimeError('预览与冻结版应保留同一组 0 至 900 毫秒的显示材料')
    partial = results['partial']['units'][0]
    if partial['coverage'] != 'partial' or partial['marked_segments'] != [
        {'segment_id': 'A', 'mark': '待复核'}
    ]:
        raise RuntimeError('AB 应仅覆盖 A 的标记')
    if results['after_conflict']['units'][0]['coverage'] != 'none':
        raise RuntimeError('旧 AB 冲突后，拆回版的 B 应保持无标记')
    if results['independent_b']['segment_ids'] != ['B']:
        raise RuntimeError('同期独立 B 页应只办理 B')
    if results['archive']['edition'] != results['split_back']['edition']:
        raise RuntimeError('结片应采用最新拆回版')
    if results['archive'] != results['archived_receipt']:
        raise RuntimeError('按号应领回结片原执')
    evidence = {
        'case_id': 'v1', 'input': {'track': track, 'groups': [['A', 'B']]},
        'expected': expected, 'actual': actual,
        'downstream_expected': frozen_expected, 'downstream_actual': frozen_actual,
        'code_paths': ['source/timing.py', 'layout/grouping.py', 'layout/preview.py',
                       'release/publish.py', 'release/units.py'],
        'oracle': '手算两个原段的最早起点 0、最晚终点 900，跨度 900 含中间空隙',
    }
    print('POINTWISE_SCENARIO ' + json.dumps(evidence, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(description='社区影像馆字幕审阅服务')
    commands = parser.add_subparsers(dest='command', required=True)
    server = commands.add_parser('serve', help='监听环回 JSON HTTP 请求')
    server.add_argument('--db', type=Path, required=True)
    server.add_argument('--port', type=int, default=8765)
    initializer = commands.add_parser('init', help='初始化或保留已有数据库')
    initializer.add_argument('--db', type=Path, required=True)
    commands.add_parser('demo', help='在独立临时库运行示例请求链')
    args = parser.parse_args()
    if args.command == 'demo':
        _demo()
    elif args.command == 'init':
        initialize_database(args.db)
    else:
        with serve(args.db, args.port) as httpd:
            print(f'字幕服务监听 127.0.0.1:{httpd.server_port}', flush=True)
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == '__main__':
    main()
