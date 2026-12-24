from __future__ import annotations

import io
import socket
import struct
import threading
import uuid

import pytest
from PIL import Image
from sqlalchemy import func, select

from app.attachments.policy import is_scannable_content_type
from app.attachments.scanner import (
    ClamAVScanner,
    MalwareScannerError,
    MalwareScanResult,
    parse_clamd_response,
)
from app.config import Settings
from app.models import attachments as attachments_table
from app.models import audit_events, outbox_events
from tests.helpers import (
    FakeStorage,
    api_upload,
    auth_headers,
    seed_membership,
    seed_tenant,
    seed_user,
)


class FakeScanner:
    def __init__(
        self,
        result: MalwareScanResult | None = None,
        error: Exception | None = None,
    ) -> None:
        self.result = result or MalwareScanResult(clean=True)
        self.error = error
        self.calls: list[bytes] = []

    def scan(self, data: bytes) -> MalwareScanResult:
        self.calls.append(data)
        if self.error is not None:
            raise self.error
        return self.result


def _png_bytes() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (64, 32), color=(20, 120, 220)).save(output, format="PNG")
    return output.getvalue()


async def _setup(client, admin_engine, email="scan@example.test"):
    user_id = await seed_user(admin_engine, email)
    tenant_id = await seed_tenant(
        admin_engine, name="Scanning", slug=f"scan-{uuid.uuid4().hex[:10]}"
    )
    await seed_membership(admin_engine, tenant_id, user_id, "owner")
    headers = await auth_headers(client, email)
    return user_id, tenant_id, headers


def test_only_potentially_malicious_types_are_scanned() -> None:
    for safe_type in (
        "text/plain",
        "text/markdown",
        "text/csv",
        "application/json",
    ):
        assert is_scannable_content_type(safe_type) is False, safe_type
    for risky_type in (
        "application/pdf",
        "application/rtf",
        "application/epub+zip",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.oasis.opendocument.text",
        "application/xml",
        "text/html",
        "image/svg+xml",
        "image/png",
        "image/jpeg",
        "video/mp4",
    ):
        assert is_scannable_content_type(risky_type) is True, risky_type


def test_clamd_response_parser() -> None:
    assert parse_clamd_response("stream: OK") == MalwareScanResult(clean=True)
    infected = parse_clamd_response("stream: Eicar-Test-Signature FOUND")
    assert infected == MalwareScanResult(clean=False, signature="Eicar-Test-Signature")
    with pytest.raises(MalwareScannerError):
        parse_clamd_response("stream: INSTREAM size limit exceeded. ERROR")
    with pytest.raises(MalwareScannerError):
        parse_clamd_response("")


class _FakeClamd:
    def __init__(self, responses: list[bytes | None]) -> None:
        self.responses = responses
        self.received: list[bytes] = []
        self.server = socket.socket()
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(2)
        self.port = self.server.getsockname()[1]
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    @staticmethod
    def _recv_exact(conn: socket.socket, size: int) -> bytes:
        data = b""
        while len(data) < size:
            chunk = conn.recv(size - len(data))
            if not chunk:
                return data
            data += chunk
        return data

    def _serve(self) -> None:
        for response in self.responses:
            conn, _ = self.server.accept()
            with conn:
                conn.settimeout(3)
                header = self._recv_exact(conn, 10)
                if not header.startswith(b"zINSTREAM\x00"):
                    continue
                payload = bytearray()
                while True:
                    raw = self._recv_exact(conn, 4)
                    if len(raw) < 4:
                        break
                    size = struct.unpack("!I", raw)[0]
                    if size == 0:
                        break
                    payload.extend(self._recv_exact(conn, size))
                self.received.append(bytes(payload))
                if response is not None:
                    conn.sendall(response)

    def close(self) -> None:
        self.server.close()
        self.thread.join(timeout=2)


def test_clamav_scanner_speaks_instream_and_parses_results() -> None:
    server = _FakeClamd(
        [
            b"stream: OK\x00",
            b"stream: Eicar-Test-Signature FOUND\x00",
        ]
    )
    try:
        scanner = ClamAVScanner(
            "127.0.0.1",
            server.port,
            timeout_seconds=3,
            max_attempts=1,
            retry_delay_seconds=0.01,
        )
        assert scanner.scan(b"clean-bytes") == MalwareScanResult(clean=True)
        infected = scanner.scan(b"virus-bytes")
        assert infected.clean is False
        assert infected.signature == "Eicar-Test-Signature"
        assert server.received == [b"clean-bytes", b"virus-bytes"]
    finally:
        server.close()


def test_clamav_scanner_retries_one_transient_failure() -> None:
    server = _FakeClamd([None, b"stream: OK\x00"])
    try:
        scanner = ClamAVScanner(
            "127.0.0.1",
            server.port,
            timeout_seconds=3,
            max_attempts=2,
            retry_delay_seconds=0.01,
        )
        assert scanner.scan(b"retry-bytes") == MalwareScanResult(clean=True)
        assert server.received == [b"retry-bytes", b"retry-bytes"]
    finally:
        server.close()


async def test_clean_scannable_upload_is_scanned_and_ready(client, admin_engine, app) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    scanner = FakeScanner()
    app.state.malware_scanner = scanner
    user_id, tenant_id, headers = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/attachments"
    data = b"%PDF-1.4 clean test"

    response = await api_upload(
        client,
        base,
        headers,
        filename="report.pdf",
        data=data,
        content_type="application/pdf",
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "ready"
    assert scanner.calls == [data]
    key = f"tenant/{tenant_id}/attachments/{body['id']}/original/report.pdf"
    assert storage.objects[key][0] == data
    _ = user_id


async def test_safe_text_uploads_are_not_scanned(client, admin_engine, app) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    scanner = FakeScanner()
    app.state.malware_scanner = scanner
    _, tenant_id, headers = await _setup(client, admin_engine, "safe@example.test")
    base = f"/v1/workspaces/{tenant_id}/attachments"

    for filename, content_type in (
        ("notes.txt", "text/plain"),
        ("readme.md", "text/markdown"),
        ("data.csv", "text/csv"),
        ("data.json", "application/json"),
    ):
        response = await api_upload(
            client,
            base,
            headers,
            filename=filename,
            data=b"plain text",
            content_type=content_type,
        )
        assert response.status_code == 201, (filename, response.text)
        assert response.json()["status"] == "ready"
    assert scanner.calls == []


async def test_infected_upload_is_deleted_audited_and_rejected(client, admin_engine, app) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    scanner = FakeScanner(result=MalwareScanResult(clean=False, signature="Eicar-Test-Signature"))
    app.state.malware_scanner = scanner
    _, tenant_id, headers = await _setup(client, admin_engine, "infected@example.test")
    base = f"/v1/workspaces/{tenant_id}/attachments"
    data = _png_bytes()

    response = await api_upload(
        client,
        base,
        headers,
        filename="photo.png",
        data=data,
        content_type="image/png",
    )
    assert response.status_code == 422, response.text
    problem = response.json()
    assert problem["type"].endswith("malware-detected")
    assert "malware" in problem["detail"].lower()
    assert scanner.calls == [data]
    # The infected original is physically deleted from object storage and no
    # attachment or thumbnail survives.
    prefix = f"tenant/{tenant_id}/attachments/"
    assert not [key for key in storage.objects if key.startswith(prefix)]
    assert any(key.startswith(prefix) for key in storage.deleted)
    listing = await client.get(base, headers=headers)
    assert listing.json() == []

    async with admin_engine.connect() as conn:
        rows = (
            await conn.execute(select(func.count()).select_from(attachments_table))
        ).scalar_one()
        outbox = (await conn.execute(select(func.count()).select_from(outbox_events))).scalar_one()
        audit = (
            (
                await conn.execute(
                    select(audit_events).where(
                        audit_events.c.action == "attachment.malware_detected"
                    )
                )
            )
            .mappings()
            .all()
        )
    assert rows == 0
    assert outbox == 0
    assert len(audit) == 1
    assert audit[0]["metadata"]["filename"] == "photo.png"
    assert audit[0]["metadata"]["signature"] == "Eicar-Test-Signature"


async def test_scanner_failure_deletes_upload_and_returns_service_error(
    client, admin_engine, app
) -> None:
    storage = FakeStorage()
    app.state.s3_storage = storage
    app.state.malware_scanner = FakeScanner(error=MalwareScannerError("ClamAV unavailable"))
    _, tenant_id, headers = await _setup(client, admin_engine, "down@example.test")
    base = f"/v1/workspaces/{tenant_id}/attachments"

    response = await api_upload(
        client,
        base,
        headers,
        filename="report.pdf",
        data=b"%PDF-1.4 scan me",
        content_type="application/pdf",
    )
    assert response.status_code == 503, response.text
    assert response.json()["type"].endswith("scanning-unavailable")
    assert storage.objects == {}
    assert any(key.endswith("/original/report.pdf") for key in storage.deleted)
    assert (await client.get(base, headers=headers)).json() == []


async def test_importing_archive_with_infected_attachment_is_rejected(client, app) -> None:
    from tests.test_phase6_export_import_zip import (
        _seed_workspace_with_notes_and_attachments,
    )

    storage = FakeStorage()
    app.state.s3_storage = storage
    app.state.malware_scanner = FakeScanner()
    env = await _seed_workspace_with_notes_and_attachments(client, app)
    headers = env["headers"]
    exported = await client.get(f"/v1/workspaces/{env['workspace']}/export.zip", headers=headers)
    assert exported.status_code == 200

    before = (await client.get("/v1/me", headers=headers)).json()["workspaces"]
    scanner = FakeScanner(result=MalwareScanResult(clean=False, signature="Eicar-Test-Signature"))
    app.state.malware_scanner = scanner
    imported = await client.post(
        "/v1/import/zip",
        params={"name": "Infected import"},
        content=exported.content,
        headers={**headers, "content-type": "application/zip"},
    )
    assert imported.status_code == 422, imported.text
    assert imported.json()["type"].endswith("malware-detected")
    # Only the scannable image was sent to the scanner; the text file was skipped.
    assert len(scanner.calls) == 1
    after = (await client.get("/v1/me", headers=headers)).json()["workspaces"]
    assert len(after) == len(before)


def test_production_requires_a_configured_scanner() -> None:
    with pytest.raises(ValueError):
        Settings(
            app_env="production",
            auth_mode="local",
            dev_session_secret="production-session-secret",
            clamav_host=None,
        )
    configured = Settings(
        app_env="production",
        auth_mode="local",
        dev_session_secret="production-session-secret",
        clamav_host="secondbrain-clamav",
    )
    assert configured.clamav_host == "secondbrain-clamav"
