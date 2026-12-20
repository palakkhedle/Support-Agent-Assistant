"""Serve a loopback-only web interface for the offline mock workflow."""

import argparse
import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from time import monotonic
from uuid import uuid4

from langgraph.types import Command
from langsmith import tracing_context

from email_assistant.demo import SAMPLES, build_demo

ASSETS = Path(__file__).with_name("web")
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
}


class DemoService:
    """Keep bounded, short-lived review sessions in memory only."""

    def __init__(self):
        self.sessions = {}
        self.lock = Lock()

    def dispatch(self, path, payload):
        """Run triage or resume a pending mock review."""
        if not isinstance(payload, dict):
            raise ValueError("Expected a JSON object.")
        with self.lock, tracing_context(enabled=False):
            now = monotonic()
            self.sessions = {key: value for key, value in self.sessions.items() if now - value[0] < 3600}
            if path == "/api/triage":
                sample = payload.get("sample")
                if not isinstance(sample, str) or sample not in SAMPLES:
                    raise ValueError("Choose a valid sample email.")
                graph = build_demo()
                session_id = str(uuid4())
                config = {"configurable": {"thread_id": session_id}}
                result = graph.invoke({"email_input": SAMPLES[sample]}, config)
                if "__interrupt__" in result:
                    if len(self.sessions) >= 256:
                        self.sessions.pop(next(iter(self.sessions)))
                    self.sessions[session_id] = (now, graph, config)
                else:
                    session_id = None
            elif path == "/api/review":
                session_id = payload.get("session_id")
                approved = payload.get("approved")
                if not isinstance(session_id, str) or type(approved) is not bool:
                    raise ValueError("A session ID and boolean approval are required.")
                if session_id not in self.sessions:
                    raise LookupError("This review has expired or was already completed. Run triage again.")
                _, graph, config = self.sessions[session_id]
                result = graph.invoke(Command(resume=approved), config)
                del self.sessions[session_id]
                session_id = None
            else:
                raise LookupError("Unknown API endpoint.")
            return {
                "mock": True,
                "session_id": session_id,
                **{key: result[key] for key in ("classification", "reason", "status", "draft") if key in result},
            }


class DemoHandler(BaseHTTPRequestHandler):
    """Serve only allowlisted assets and same-origin JSON requests."""

    def respond(self, status, body, content_type="application/json; charset=utf-8"):
        """Write a response with browser security and cache headers."""
        data = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def valid_host(self):
        """Reject non-loopback host headers to limit DNS rebinding."""
        port = self.server.server_port
        return self.headers.get("Host") in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def do_GET(self):
        """Return sample messages or a known frontend asset."""
        if not self.valid_host():
            self.respond(403, {"error": "Use the local server address."})
        elif self.path == "/api/samples":
            self.respond(200, [{"id": name, **email} for name, email in SAMPLES.items()])
        elif self.path in STATIC:
            filename, content_type = STATIC[self.path]
            self.respond(200, (ASSETS / filename).read_bytes(), content_type)
        else:
            self.respond(404, {"error": "Not found."})

    def do_POST(self):
        """Validate a small same-origin JSON payload before running the demo."""
        allowed_origin = f"http://{self.headers.get('Host')}"
        if not self.valid_host() or self.headers.get("Origin", allowed_origin) != allowed_origin:
            self.respond(403, {"error": "Cross-origin requests are not allowed."})
            return
        if self.path not in {"/api/triage", "/api/review"}:
            self.respond(404, {"error": "Not found."})
            return
        if self.headers.get_content_type() != "application/json":
            self.respond(415, {"error": "Use application/json."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                raise ValueError("Request must contain at most 4096 bytes of JSON.")
            payload = json.loads(self.rfile.read(size))
            result = self.server.service.dispatch(self.path, payload)
        except (ValueError, UnicodeDecodeError) as error:
            self.respond(400, {"error": str(error)})
        except LookupError as error:
            self.respond(409, {"error": str(error)})
        except Exception:
            logging.exception("Mock workflow failed")
            self.respond(500, {"error": "The mock workflow failed. Try running triage again."})
        else:
            self.respond(200, result)


def create_server(port=8080):
    """Create a server bound to localhost, never the public network."""
    server = ThreadingHTTPServer(("127.0.0.1", port), DemoHandler)
    server.service = DemoService()
    return server


def main():
    """Start the local mock frontend."""
    parser = argparse.ArgumentParser(description="Local support assistant frontend. Mock mode only; no API keys required.")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    with create_server(args.port) as server:
        print(f"Support Agent Assistant: http://127.0.0.1:{server.server_port}", flush=True)
        print("MOCK MODE: predefined replies, no AI calls or real email delivery.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
