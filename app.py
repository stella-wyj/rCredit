"""Start rCredit on http://127.0.0.1:4173 with python3 app.py."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock

from sync import PUBLIC, refresh

updating = Lock()


class App(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC), **kwargs)

    def do_POST(self):
        if self.path != '/refresh':
            return self.send_error(404)
        if (self.headers.get('Host') not in {'127.0.0.1:4173', 'localhost:4173'}
                or self.headers.get('X-rCredit') != 'refresh'):
            return self.send_error(403)
        if not updating.acquire(blocking=False):
            return self.send_error(409)
        try:
            refresh()
        except Exception:
            self.send_error(502, 'Refresh failed; retained previous catalogue')
            raise
        finally:
            updating.release()
        self.send_response(204)
        self.end_headers()


if __name__ == '__main__':
    ThreadingHTTPServer(('127.0.0.1', 4173), App).serve_forever()
