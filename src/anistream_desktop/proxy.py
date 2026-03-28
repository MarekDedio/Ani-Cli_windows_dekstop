from __future__ import annotations

from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import re
import threading
import time
from typing import Callable
from urllib.parse import parse_qs, quote, urljoin, urlparse
from uuid import uuid4

import requests


HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
}
PLAYLIST_URI_PATTERN = re.compile(r'URI="([^"]+)"')
PROXY_USER_AGENT = "AniStreamDesktop/0.1"


@dataclass(slots=True)
class StreamTicket:
    remote_url: str
    referrer: str
    title: str = ""
    created_at: float = field(default_factory=time.time)


def rewrite_playlist_urls(
    playlist_text: str,
    base_url: str,
    proxy_url_builder: Callable[[str], str],
) -> str:
    rewritten_lines: list[str] = []
    preserve_trailing_newline = playlist_text.endswith("\n")

    for raw_line in playlist_text.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            rewritten_lines.append(raw_line)
            continue

        if stripped.startswith("#"):
            line = PLAYLIST_URI_PATTERN.sub(
                lambda match: f'URI="{proxy_url_builder(urljoin(base_url, match.group(1)))}"',
                raw_line,
            )
            rewritten_lines.append(line)
            continue

        rewritten_lines.append(proxy_url_builder(urljoin(base_url, stripped)))

    output = "\n".join(rewritten_lines)
    if preserve_trailing_newline:
        output += "\n"
    return output


class LocalStreamProxy:
    def __init__(self, host: str = "127.0.0.1") -> None:
        self._host = host
        self._tickets: dict[str, StreamTicket] = {}
        self._lock = threading.Lock()
        self._session = requests.Session()
        self._server = ThreadingHTTPServer((host, 0), self._build_handler())
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def base_url(self) -> str:
        return f"http://{self._host}:{self._server.server_port}"

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._session.close()

    def register_stream(self, remote_url: str, referrer: str, title: str = "") -> str:
        self._prune_old_tickets()
        token = uuid4().hex
        with self._lock:
            self._tickets[token] = StreamTicket(remote_url=remote_url, referrer=referrer, title=title)
        return f"{self.base_url}/play/{token}"

    def _build_handler(self) -> type[BaseHTTPRequestHandler]:
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "AniStreamProxy/1.0"

            def do_GET(self) -> None:  # noqa: N802
                proxy._handle_request(self, send_body=True)

            def do_HEAD(self) -> None:  # noqa: N802
                proxy._handle_request(self, send_body=False)

            def log_message(self, format: str, *args: object) -> None:
                return

        return Handler

    def _prune_old_tickets(self) -> None:
        cutoff = time.time() - 6 * 60 * 60
        with self._lock:
            stale = [token for token, ticket in self._tickets.items() if ticket.created_at < cutoff]
            for token in stale:
                self._tickets.pop(token, None)

    def _get_ticket(self, token: str) -> StreamTicket | None:
        with self._lock:
            return self._tickets.get(token)

    def _build_nested_proxy_url(self, token: str, target_url: str) -> str:
        return f"{self.base_url}/proxy/{token}?url={quote(target_url, safe='')}"

    def _handle_request(self, handler: BaseHTTPRequestHandler, send_body: bool) -> None:
        parsed = urlparse(handler.path)
        path_parts = [part for part in parsed.path.split("/") if part]
        if len(path_parts) < 2:
            self._send_error(handler, 404, "Stream was not found.")
            return

        mode, token = path_parts[0], path_parts[1]
        ticket = self._get_ticket(token)
        if not ticket:
            self._send_error(handler, 404, "Stream ticket expired.")
            return

        if mode == "play":
            target_url = ticket.remote_url
        elif mode == "proxy":
            query = parse_qs(parsed.query)
            target_url = query.get("url", [None])[0]
            if not target_url:
                self._send_error(handler, 400, "Missing target URL.")
                return
        else:
            self._send_error(handler, 404, "Unsupported stream route.")
            return

        headers = {"Referer": ticket.referrer, "User-Agent": PROXY_USER_AGENT}
        range_header = handler.headers.get("Range")
        if range_header:
            headers["Range"] = range_header

        try:
            upstream = self._session.get(
                target_url,
                headers=headers,
                stream=True,
                timeout=30,
                allow_redirects=True,
            )
        except requests.RequestException as exc:
            self._send_error(handler, 502, f"Upstream request failed: {exc}")
            return

        try:
            self._forward_response(handler, upstream, token, send_body)
        finally:
            upstream.close()

    def _forward_response(
        self,
        handler: BaseHTTPRequestHandler,
        upstream: requests.Response,
        token: str,
        send_body: bool,
    ) -> None:
        head = upstream.raw.read(4096, decode_content=False)
        if self._looks_like_playlist(head, upstream.headers.get("Content-Type", ""), upstream.url):
            playlist_data = head + upstream.raw.read()
            playlist_text = playlist_data.decode("utf-8", errors="replace")
            rewritten = rewrite_playlist_urls(
                playlist_text,
                upstream.url,
                lambda target: self._build_nested_proxy_url(token, target),
            )
            payload = rewritten.encode("utf-8")
            handler.send_response(upstream.status_code)
            handler.send_header("Content-Type", "application/vnd.apple.mpegurl")
            handler.send_header("Content-Length", str(len(payload)))
            handler.send_header("Cache-Control", "no-store")
            handler.end_headers()
            if send_body:
                handler.wfile.write(payload)
            return

        handler.send_response(upstream.status_code)
        for name, value in upstream.headers.items():
            lowered = name.lower()
            if lowered in HOP_BY_HOP_HEADERS:
                continue
            if lowered == "content-encoding":
                continue
            handler.send_header(name, value)
        handler.end_headers()

        if not send_body:
            return

        if head:
            handler.wfile.write(head)
        for chunk in upstream.iter_content(chunk_size=64 * 1024):
            if chunk:
                handler.wfile.write(chunk)

    @staticmethod
    def _looks_like_playlist(head: bytes, content_type: str, url: str) -> bool:
        lowered_type = content_type.lower()
        lowered_url = url.lower()
        if "mpegurl" in lowered_type or lowered_url.endswith(".m3u8"):
            return True

        sample = head.decode("utf-8", errors="ignore").lstrip()
        return sample.startswith("#EXTM3U")

    @staticmethod
    def _send_error(handler: BaseHTTPRequestHandler, status_code: int, message: str) -> None:
        payload = message.encode("utf-8", errors="replace")
        handler.send_response(status_code)
        handler.send_header("Content-Type", "text/plain; charset=utf-8")
        handler.send_header("Content-Length", str(len(payload)))
        handler.end_headers()
        handler.wfile.write(payload)
