import argparse
from pathlib import Path

from closeout.service import serve


def serve_api(database, port):
    server = serve(database, port)

    class ApiHandler(server.RequestHandlerClass):
        def do_GET(self):
            if self.path == "/ready":
                self._reply(200, {"ready": True})
                return
            super().do_GET()

    server.RequestHandlerClass = ApiHandler
    return server


def main():
    parser = argparse.ArgumentParser(description="字幕审阅服务")
    parser.add_argument("--host", choices=("127.0.0.1",), required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--db", type=Path, required=True)
    args = parser.parse_args()
    with serve_api(args.db, args.port) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
