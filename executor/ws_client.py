"""Small WebSocket client for the Mac executor."""

from __future__ import annotations

import base64
import json
import os
import socket
import ssl
import struct
from pathlib import Path
from urllib.parse import urlparse

CERT_PATH = Path(__file__).resolve().parent / "certs" / "cert.pem"


class WebSocketClient:
    def __init__(self, url: str):
        self.url = url
        self.sock: socket.socket | None = None

    def connect(self, timeout: float = 5.0) -> None:
        parsed = urlparse(self.url)
        if parsed.scheme != "wss" or not parsed.hostname:
            raise ValueError("server must be a wss:// address")
        if not CERT_PATH.exists():
            raise ConnectionError("executor certificate is missing")
        port = parsed.port or 443
        path = parsed.path or "/"
        raw = socket.create_connection((parsed.hostname, port), timeout=timeout)
        context = ssl.create_default_context(cafile=str(CERT_PATH))
        sock = context.wrap_socket(raw, server_hostname=parsed.hostname)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        request = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {parsed.hostname}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "\r\n"
        )
        sock.sendall(request.encode("ascii"))
        response = b""
        while b"\r\n\r\n" not in response:
            chunk = sock.recv(4096)
            if not chunk:
                raise ConnectionError("server closed during WebSocket handshake")
            response += chunk
        status = response.split(b"\r\n", 1)[0]
        if b"101" not in status:
            raise ConnectionError("server did not accept the WebSocket")
        sock.settimeout(None)
        self.sock = sock

    def send_json(self, payload: dict) -> None:
        self._send_text(json.dumps(payload))

    def recv_json(self) -> dict:
        return json.loads(self._recv_text())

    def close(self) -> None:
        if self.sock is not None:
            try:
                self.sock.close()
            finally:
                self.sock = None

    def _send_text(self, text: str) -> None:
        if self.sock is None:
            raise ConnectionError("WebSocket is not connected")
        payload = text.encode("utf-8")
        header = bytearray([0x81])
        mask_bit = 0x80
        length = len(payload)
        if length < 126:
            header.append(mask_bit | length)
        elif length < 65536:
            header.append(mask_bit | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(mask_bit | 127)
            header.extend(struct.pack("!Q", length))
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + mask + masked)

    def _recv_text(self) -> str:
        if self.sock is None:
            raise ConnectionError("WebSocket is not connected")
        while True:
            first = self._read(2)
            opcode = first[0] & 0x0F
            masked = (first[1] & 0x80) != 0
            length = first[1] & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._read(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._read(8))[0]
            mask = self._read(4) if masked else b""
            payload = self._read(length)
            if masked:
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
            if opcode == 0x8:
                raise ConnectionError("server closed the WebSocket")
            if opcode == 0x9:
                self._send_pong(payload)
                continue
            if opcode == 0x1:
                return payload.decode("utf-8")

    def _send_pong(self, payload: bytes) -> None:
        if self.sock is None:
            return
        header = bytearray([0x8A, 0x80 | len(payload)])
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + mask + masked)

    def _read(self, count: int) -> bytes:
        if self.sock is None:
            raise ConnectionError("WebSocket is not connected")
        data = b""
        while len(data) < count:
            chunk = self.sock.recv(count - len(data))
            if not chunk:
                raise ConnectionError("WebSocket closed")
            data += chunk
        return data
