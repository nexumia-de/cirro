"""A real HTTP/1.1 server on this machine that keeps connections open, as
DWD's does, and counts them."""

import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Server:
    def __init__(self, url):
        self.url = url
        self.requests = []  # (number of the connection, path)
        self.opened = 0
        self.closed = threading.Semaphore(0)  # released for each that ended


@contextmanager
def serving(answer):
    """`answer(handler)` sends the answer to a GET. → Server"""

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True

        def setup(self):
            super().setup()
            server.opened += 1
            self.number = server.opened

        def finish(self):
            super().finish()
            server.closed.release()

        def do_GET(self):
            server.requests.append((self.number, self.path))
            try:
                answer(self)
            except ConnectionError:  # the client had enough
                self.close_connection = True

        def reply(self, status, body=b"", **headers):
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name.replace("_", "-"), value)
            if status != 304:
                self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    httpd.daemon_threads = True
    server = Server(f"http://127.0.0.1:{httpd.server_port}/")
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        yield server
    finally:
        httpd.shutdown()
        httpd.server_close()
