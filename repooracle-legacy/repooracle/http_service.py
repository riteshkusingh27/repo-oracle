"""Expose the in-memory Repo Oracle through the assignment's HTTP contract."""

import argparse
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from urllib.parse import parse_qs, urlsplit

from .oracle import Oracle


class OracleServer(ThreadingHTTPServer):
    def __init__(self, address):
        super().__init__(address, OracleHandler)
        self.oracle = Oracle()
        self.state_lock = Lock()


class OracleHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload, status=200):
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        route = urlsplit(self.path)
        oracle = self.server.oracle
        if route.path == "/v1/head":
            with self.server.state_lock:
                result = {"head_seq": oracle.head, "head_commit_id": oracle.commit_ids[oracle.head]}
        elif route.path == "/v1/index-hash":
            (as_of, *_) = parse_qs(route.query, keep_blank_values=True).get("as_of", ["HEAD"])
            if re.fullmatch(r"-?[0-9]+", as_of):
                try:
                    as_of = int(as_of)
                except ValueError:
                    self._send_json({"status": "UNKNOWN_COMMIT"})
                    return
            with self.server.state_lock:
                result = oracle.index_hash(as_of)
        else:
            self._send_json({"error": "Unknown endpoint"}, 404)
            return
        self._send_json(result)

    def do_POST(self):
        path = urlsplit(self.path).path
        if path not in ("/v1/commits", "/v1/search"):
            self._send_json({"error": "Unknown endpoint"}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                raise ValueError("Expected a JSON body")
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, RecursionError):
            self._send_json({"error": "Expected a valid JSON body"}, 400)
            return

        oracle = self.server.oracle
        if path == "/v1/commits":
            events = body if isinstance(body, list) else [body]
            with self.server.state_lock:
                result = [oracle.commit(event) for event in events]
        else:
            if not isinstance(body, dict) or not isinstance(body.get("question"), str):
                self._send_json({"error": "Expected a string question"}, 400)
                return
            with self.server.state_lock:
                result = oracle.search(body["question"], body.get("as_of", "HEAD"), body.get("top_k", 5))
        self._send_json(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    with OracleServer((args.host, args.port)) as server:
        print(f"Repo Oracle listening on {args.host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
