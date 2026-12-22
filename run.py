"""Local runner. No third-party packages needed. See Dockerfile for deployment."""
import os
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server
from rescue.web import build_app, start_worker


class ThreadedServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class QuietHandler(WSGIRequestHandler):
    def log_message(self, format, *args):
        # URLs may contain capability tokens. Disable access logging.
        pass


if __name__ == "__main__":
    app = build_app()
    host = os.getenv("HOST", "127.0.0.1")
    if host not in ("127.0.0.1", "localhost", "::1") and not app.ops_token:
        raise SystemExit("An OPS_TOKEN is required before binding to a non-loopback host.")
    port = int(os.getenv("PORT", "8080"))
    stop = start_worker(app)
    print(f"NDR Rescue running at http://{host}:{port} ({'simulator' if app.engine.demo else 'TMS sandbox'})", flush=True)
    try:
        with make_server(host, port, app, server_class=ThreadedServer, handler_class=QuietHandler) as server:
            server.serve_forever()
    finally:
        stop.set()
