#!/usr/bin/env python3
"""Local SSE timing demonstration. Python 3.9+, standard library, synthetic data."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from time import monotonic, sleep
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler, Request

COUNT, PERIOD = 21, 0.100


class Stream(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        path = urlsplit(self.path).path
        if path not in ("/events", "/bunched"):
            self.send_error(404)
            return
        group = 1 if path == "/events" else 5
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Transfer-Encoding", "chunked")
        self.send_header("Connection", "close")
        self.end_headers()
        start = monotonic()
        pending = bytearray()
        try:
            for n in range(1, COUNT + 1):
                sleep(max(0, start + n * PERIOD - monotonic()))
                pending.extend(f"data: {n}\n\n".encode("ascii"))
                if (n - 1) % group == 0 or n == COUNT:
                    self.wfile.write(f"{len(pending):x}\r\n".encode() + pending + b"\r\n")
                    self.wfile.flush()
                    pending.clear()
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
        except (ConnectionError, TimeoutError):
            self.close_connection = True


def watch(url):
    """Read complete, single-line events from this probe, including the blank line."""
    req = Request(url, headers={"Accept": "text/event-stream", "Accept-Encoding": "identity"})
    client = build_opener(ProxyHandler({}))
    started = monotonic()
    times = []
    with client.open(req, timeout=10) as stream:
        if stream.headers.get_content_type() != "text/event-stream":
            raise SystemExit("Expected text/event-stream")
        for n in range(1, COUNT + 1):
            data = stream.readline(256)
            end = stream.readline(256)
            if data.strip() != f"data: {n}".encode() or end not in (b"\n", b"\r\n"):
                raise SystemExit(f"Missing or malformed event {n}")
            times.append((monotonic() - started) * 1000)
        if stream.read(1):
            raise SystemExit("Unexpected data after final event")
    print("event  elapsed_ms    gap_ms")
    for i, t in enumerate(times):
        gap = f"{t - times[i - 1]:.1f}" if i else "-"
        print(f"{i+1:5}  {t:10.1f}  {gap:>8}")
    print(f"First {times[0]:.1f} ms   Last {times[-1]:.1f} ms   "
          f"Longest gap {max(b-a for a,b in zip(times,times[1:])):.1f} ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("serve").add_argument("--port", type=int, default=8765)
    commands.add_parser("watch").add_argument("url")
    args = parser.parse_args()
    if args.action == "serve":
        with ThreadingHTTPServer(("127.0.0.1", args.port), Stream) as server:
            print(f"Listening on http://127.0.0.1:{server.server_port}/events and /bunched", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    else:
        watch(args.url)
