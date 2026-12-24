"""ClamAV scanner client for the separate scanner container (ADR 0064).

The API talks to a ClamAV daemon over its INSTREAM TCP protocol. The scanner
runs in its own Deployment/container in the test cluster and in Compose; the
API never executes antivirus code in-process.
"""

from __future__ import annotations

import socket
import struct
import time
from dataclasses import dataclass
from typing import Protocol

CHUNK_SIZE = 64 * 1024


class MalwareScannerError(Exception):
    """The scanner could not complete a scan (unavailable, timeout, error)."""


@dataclass(frozen=True)
class MalwareScanResult:
    clean: bool
    signature: str | None = None


class MalwareScanner(Protocol):
    def scan(self, data: bytes) -> MalwareScanResult: ...


def parse_clamd_response(response: str) -> MalwareScanResult:
    """Parse a clamd INSTREAM response line (without the trailing NUL)."""
    text = response.strip()
    if not text:
        raise MalwareScannerError("ClamAV returned an empty response")
    if text.endswith(" OK") or text == "OK":
        return MalwareScanResult(clean=True)
    if text.endswith(" FOUND"):
        prefix = text[: -len(" FOUND")].strip()
        if ":" in prefix:
            prefix = prefix.split(":", 1)[1].strip()
        signature = prefix or "unknown"
        return MalwareScanResult(clean=False, signature=signature)
    raise MalwareScannerError(f"ClamAV scan failed: {text[:200]}")


class ClamAVScanner:
    """Synchronous clamd INSTREAM client (called via asyncio.to_thread)."""

    def __init__(
        self,
        host: str,
        port: int = 3310,
        *,
        timeout_seconds: float = 30.0,
        max_attempts: int = 2,
        retry_delay_seconds: float = 0.25,
    ) -> None:
        if not host:
            raise ValueError("ClamAV host is required")
        self.host = host
        self.port = int(port)
        self.timeout_seconds = float(timeout_seconds)
        self.max_attempts = max(1, int(max_attempts))
        self.retry_delay_seconds = max(0.0, float(retry_delay_seconds))

    def scan(self, data: bytes) -> MalwareScanResult:
        last_error: Exception | None = None
        for attempt in range(self.max_attempts):
            try:
                return self._scan_once(data)
            except (OSError, TimeoutError, MalwareScannerError) as exc:
                last_error = exc
                if attempt + 1 < self.max_attempts and self.retry_delay_seconds:
                    time.sleep(self.retry_delay_seconds * (attempt + 1))
        raise MalwareScannerError("ClamAV scan failed") from last_error

    def _scan_once(self, data: bytes) -> MalwareScanResult:
        with socket.create_connection((self.host, self.port), timeout=self.timeout_seconds) as sock:
            sock.settimeout(self.timeout_seconds)
            sock.sendall(b"zINSTREAM\x00")
            for offset in range(0, len(data), CHUNK_SIZE):
                chunk = data[offset : offset + CHUNK_SIZE]
                sock.sendall(struct.pack("!I", len(chunk)))
                sock.sendall(chunk)
            sock.sendall(struct.pack("!I", 0))
            chunks: list[bytes] = []
            while True:
                received = sock.recv(4096)
                if not received:
                    break
                chunks.append(received)
                if b"\x00" in received:
                    break
        raw = b"".join(chunks).split(b"\x00", 1)[0]
        try:
            response = raw.decode("utf-8", "replace")
        except Exception as exc:  # noqa: BLE001
            raise MalwareScannerError("Invalid ClamAV response") from exc
        return parse_clamd_response(response)
