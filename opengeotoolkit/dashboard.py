"""A loopback-only web viewer for the route comparison engine."""

import base64
import binascii
import json
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files

from .receipts import analyze


MAX_FILE = 1024 * 1024
MAX_REQUEST = 2 * (((MAX_FILE + 2) // 3) * 4) + 4096
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}


def _file_bytes(value):
    if not isinstance(value, str):
        raise ValueError("Choose two route files.")
    try:
        raw = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Could not read the uploaded file.") from exc
    if len(raw) > MAX_FILE:
        raise ValueError("Each route file must be at most 1 MiB.")
    return raw


class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _respond(self, status, content_type, body):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; "
                         "base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status, value):
        self._respond(status, "application/json", json.dumps(value, allow_nan=False).encode("utf-8"))

    def _local_request(self):
        port = self.server.server_port
        host = self.headers.get("Host")
        if host not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            self._json(403, {"error": "Open the local URL printed by the dashboard."})
            return False
        origin = self.headers.get("Origin")
        if origin is not None and origin != f"http://{host}":
            self._json(403, {"error": "Open the dashboard in its own browser tab."})
            return False
        return True

    def do_GET(self):
        if not self._local_request():
            return
        asset = ASSETS.get(self.path)
        if asset is None:
            self._json(404, {"error": "Page not found."})
            return
        name, content_type = asset
        data = files("opengeotoolkit").joinpath("web", name).read_bytes()
        self._respond(200, content_type, data)

    def do_POST(self):
        if not self._local_request():
            return
        if self.path != "/api/compare":
            self._json(404, {"error": "Page not found."})
            return
        if self.headers.get_content_type() != "application/json":
            self._json(415, {"error": "Expected a JSON comparison request."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_REQUEST:
                self._json(413, {"error": "Choose two JSON files of at most 1 MiB each."})
                return
            data = json.loads(self.rfile.read(size).decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Expected a JSON comparison request.")
            result = analyze(_file_bytes(data.get("first")), _file_bytes(data.get("second")),
                             data.get("samples", 32), data.get("allow_reverse", False))
        except (ValueError, RecursionError) as exc:
            self._json(400, {"error": str(exc)})
            return
        self._json(200, result)


def serve(port=0, open_browser=True):
    if not 0 <= port <= 65535:
        raise ValueError("Port must be between 0 and 65535.")
    with ThreadingHTTPServer(("127.0.0.1", port), DashboardHandler) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"OpenGeoToolkit dashboard at {url} (Ctrl+C to stop)", flush=True)
        if open_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
