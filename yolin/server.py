"""A small local web server for the preview and the recorder."""

import json
import mimetypes
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
from urllib.parse import parse_qsl, unquote, urlsplit

from yolin import RUNTIME, YolinError, brand, narration, own_voice, themes, timeline
from yolin.shapes import SHAPES

LONGEST_REQUEST = 10_000  # bytes
LONGEST_UPLOAD = 100_000_000

mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("video/webm", ".webm")

# Tell the browser to load nothing from anywhere else, whatever a scene's script asks for.
ONLY_LOCAL = ("default-src 'self' blob: data:; script-src 'self' 'unsafe-inline'; "
              "style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; form-action 'none'")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128  # several browsers load the page at once while recording

    def __init__(self, project: Path, port: int = 0):
        self.project = project.resolve()
        self.status = {"version": None, "error": None, "building": False,
                       "shapes": list(SHAPES)}
        self.busy = threading.Lock()  # held by whatever is writing the cache
        self.saver = None  # the preview has one, to save videos from its panel (yolin/save.py)
        super().__init__(("127.0.0.1", port), Handler)
        self.url = f"http://127.0.0.1:{self.server_port}"

    def server_bind(self):
        # The standard version also looks up this computer's network name. We don't
        # need it, and on a Mac it can bring up the "find devices" permission prompt.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def find(self, path: str) -> Path | None:
        """Map a URL path to a file. Only what the page needs is served."""
        if path == "/":
            return RUNTIME / "preview.html"
        if path == "/project/style.css":
            file = self.project / "style.css"
            return file if file.is_file() else None
        for prefix, folder in (
            ("/runtime/", RUNTIME),
            ("/project/inputs/", self.project / "inputs"),
            ("/project/scenes/", self.project / "scenes"),
            ("/project/cache/", self.project / "cache"),
            ("/project/out/", self.project / "out"),
            ("/project/narration/", self.project / "narration"),
        ):
            if path.startswith(prefix):
                file = (folder / path.removeprefix(prefix)).resolve()
                return file if file.is_relative_to(folder.resolve()) and file.is_file() else None
        return None

    def start(self) -> None:
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def fingerprint(self) -> tuple:
        """Changes whenever the storyboard, the styles, a scene, an input file, or the user's brand or themes do."""
        files = [self.project / "storyboard.json", self.project / "style.css", *map(themes.path, themes.own()), *brand.files(), *own_voice.files(), *narration.files(self.project),
                 *sorted((self.project / "inputs").rglob("*")),
                 *sorted((self.project / "scenes").rglob("*"))]
        found = []
        for file in files:
            try:
                stat = file.stat()
                found.append((str(file), stat.st_mtime_ns, stat.st_size))
            except FileNotFoundError:
                pass
        return tuple(found)

    def watch(self, stop: threading.Event) -> None:
        """Rebuild after each change until told to stop."""
        seen = None
        version = 0
        while not stop.is_set():
            current = self.fingerprint()
            # While a video is being saved, changes wait, so they don't end up in half of it.
            if current != seen and self.busy.acquire(blocking=False):
                seen = current
                self.status = {**self.status, "building": True}
                try:
                    timeline.build(self.project, stale=lambda: self.fingerprint() != current)
                    version += 1
                    result = {"version": version, "error": None}
                    print(f"Built version {version}", flush=True)
                except own_voice.Interrupted:
                    continue  # with the change, and what's been read is kept
                except YolinError as error:
                    result = {"error": str(error)}
                    print(error, flush=True)
                except Exception as error:  # keep the preview alive and show what happened
                    traceback.print_exc()
                    result = {"error": f"Unexpected problem: {error}"}
                finally:
                    self.busy.release()
                self.status = {**self.status, **result, "building": False}
            stop.wait(0.5)


class Handler(BaseHTTPRequestHandler):
    server: Server

    def do_GET(self):
        # Refuse other host names, so a website can't reach this server through DNS tricks.
        if not self.is_local():
            return self.send_error(403)
        path = unquote(urlsplit(self.path).path)
        if path == "/status":
            return self.answer({**self.server.status, "themes": themes.names(), "reading": own_voice.progress, "saving": self.server.saver and self.server.saver.state})
        if view := self.server.saver and self.server.saver.views.get(path):
            return self.attempt(view, {})
        name = path.removeprefix("/runtime/themes/").removesuffix(".css")
        if name in themes.own():
            return self.reply(themes.css(name).encode(), "text/css")
        file = self.server.find(path)
        if file is None:
            return self.send_error(404)
        kind = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        self.reply(file.read_bytes(), kind)

    def is_local(self) -> bool:
        return self.headers.get("Host", "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost")

    def do_POST(self):
        """What the buttons in the preview ask for. Other websites can't: a browser says where a request
        comes from, and only lets a page send JSON or files to its own server."""
        path = urlsplit(self.path).path
        upload = self.server.saver and self.server.saver.uploads.get(path)
        if (not self.is_local() or self.headers.get("Origin") != f"http://{self.headers.get('Host')}"
                or self.headers.get_content_type() != ("application/octet-stream" if upload else "application/json")):
            return self.send_error(403)
        action = upload or self.server.saver and self.server.saver.actions.get(path)
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not action or not 0 < length <= (LONGEST_UPLOAD if upload else LONGEST_REQUEST):
                return self.send_error(404 if not action else 413)
            body = self.rfile.read(length)
            if upload:
                return self.attempt(lambda data: upload(data, dict(parse_qsl(urlsplit(self.path).query))), body)
            request = json.loads(body)
            if not isinstance(request, dict):
                raise ValueError
        except ValueError:
            return self.send_error(400)
        self.attempt(action, request)

    def attempt(self, action, request: dict | bytes) -> None:
        try:
            self.answer(action(request) or {})
        except YolinError as error:
            self.answer({"error": str(error)})

    def answer(self, data: dict) -> None:
        self.reply(json.dumps(data).encode(), "application/json")

    def reply(self, body: bytes, kind: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", f"{kind}; charset=utf-8" if kind.startswith("text/") else kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", ONLY_LOCAL)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the page moved on

    def log_message(self, *args):
        pass
