from fastapi.testclient import TestClient
from fastapi import HTTPException
import pytest

from app.core.config import Settings
from app.main import app


def test_api_requires_bearer_token_when_configured(monkeypatch):
    import app.core.security as security
    token = "phase-six-test-token-that-is-long-enough-123456"
    monkeypatch.setattr(security, "get_settings", lambda: Settings(api_access_token=token))
    with TestClient(app) as client:
        assert client.get("/api/v1/documents").status_code == 401
        assert client.get("/api/v1/documents", headers={"Authorization": "Bearer wrong"}).status_code == 401
        response = client.get("/api/v1/documents", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        assert response.headers.get("x-request-id")


def test_production_settings_reject_weak_or_unscanned_configuration():
    with pytest.raises(ValueError):
        Settings(app_env="production", api_access_token="weak", clamav_host="clamav", clamav_required=True)
    with pytest.raises(ValueError):
        Settings(app_env="production", api_access_token="a" * 48, clamav_required=False)


def test_production_requires_explicit_cors_origins():
    with pytest.raises(ValueError):
        Settings(app_env="production", api_access_token="a" * 48,
                 clamav_host="clamav", clamav_required=True, cors_origins=["*"])


def test_rate_limit_returns_retry_after(monkeypatch):
    from fastapi import FastAPI
    import app.core.security as security
    token = "phase-six-test-token-that-is-long-enough-123456"
    settings = Settings(api_access_token=token, rate_limit_per_minute=1)
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    test_app = FastAPI()
    test_app.add_middleware(security.SecurityMiddleware)

    @test_app.get("/api/v1/probe")
    def probe():
        return {"status": "ok"}

    with TestClient(test_app) as client:
        headers = {"Authorization": f"Bearer {token}"}
        assert client.get("/api/v1/probe", headers=headers).status_code == 200
        limited = client.get("/api/v1/probe", headers=headers)
        assert limited.status_code == 429
        assert limited.headers["retry-after"] == "60"


def test_clamav_required_fails_closed_when_not_configured(tmp_path, monkeypatch):
    import app.services.storage as storage
    monkeypatch.setattr(storage, "get_settings", lambda: Settings(clamav_required=True))
    sample = tmp_path / "sample.pdf"
    sample.write_bytes(b"%PDF-1.7")
    with pytest.raises(HTTPException) as error:
        storage.scan_with_clamav(sample)
    assert error.value.status_code == 503


def test_clamav_stream_protocol_accepts_clean_file(tmp_path, monkeypatch):
    import socketserver
    import threading
    import app.services.storage as storage

    class Scanner(socketserver.BaseRequestHandler):
        def read_exact(self, size):
            data = bytearray()
            while len(data) < size:
                data.extend(self.request.recv(size - len(data)))
            return bytes(data)

        def handle(self):
            command = self.read_exact(len(b"zINSTREAM") + 1)
            assert command == b"zINSTREAM" + bytes([0])
            while True:
                size = int.from_bytes(self.read_exact(4), "big")
                if size == 0:
                    break
                self.read_exact(size)
            self.request.sendall(b"stream: OK" + bytes([0]))

    class Server(socketserver.TCPServer):
        allow_reuse_address = True

    with Server(("127.0.0.1", 0), Scanner) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        monkeypatch.setattr(storage, "get_settings", lambda: Settings(
            clamav_host="127.0.0.1", clamav_port=server.server_address[1], clamav_required=True
        ))
        sample = tmp_path / "clean.pdf"
        sample.write_bytes(b"%PDF-1.7" + bytes([10]) + b"clean")
        storage.scan_with_clamav(sample)
        server.shutdown()
        thread.join(timeout=2)


def test_security_headers_are_present(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers.get("x-request-id")


def test_upload_is_rejected_if_malware_scanner_flags_file(client, valid_pdf, monkeypatch):
    import app.services.storage as storage

    def reject(_path):
        raise HTTPException(status_code=422, detail="The uploaded PDF was flagged by malware scanning")

    monkeypatch.setattr(storage, "scan_with_clamav", reject)
    response = client.post("/api/v1/documents", files={"file": ("infected.pdf", valid_pdf, "application/pdf")})
    assert response.status_code == 422
    assert client.get("/api/v1/documents").json()["total"] == 0



def test_extraction_can_be_queued_and_processed_by_worker(client, valid_pdf):
    from app.worker import process_next_job

    uploaded = client.post("/api/v1/documents", files={"file": ("queued.pdf", valid_pdf, "application/pdf")})
    assert uploaded.status_code == 201
    document_id = uploaded.json()["id"]
    queued = client.post(f"/api/v1/documents/{document_id}/extract/jobs?use_ocr=false")
    assert queued.status_code == 202
    job_id = queued.json()["id"]
    assert queued.json()["status"] == "queued"

    assert process_next_job(client.app.state.test_session_factory) is True
    status = client.get(f"/api/v1/jobs/{job_id}")
    assert status.status_code == 200
    assert status.json()["status"] == "completed"
    assert client.get(f"/api/v1/documents/{document_id}/extraction").status_code == 200


def test_duplicate_active_extraction_job_is_not_enqueued_twice(client, valid_pdf):
    uploaded = client.post("/api/v1/documents", files={"file": ("queued.pdf", valid_pdf, "application/pdf")})
    document_id = uploaded.json()["id"]
    first = client.post(f"/api/v1/documents/{document_id}/extract/jobs?use_ocr=false")
    second = client.post(f"/api/v1/documents/{document_id}/extract/jobs?use_ocr=false")
    assert first.status_code == second.status_code == 202
    assert first.json()["id"] == second.json()["id"]


def test_document_deletion_cleans_up_queued_jobs(client, valid_pdf):
    uploaded = client.post("/api/v1/documents", files={"file": ("queued-delete.pdf", valid_pdf, "application/pdf")})
    document_id = uploaded.json()["id"]
    queued = client.post(f"/api/v1/documents/{document_id}/extract/jobs?use_ocr=false")
    job_id = queued.json()["id"]
    assert client.delete(f"/api/v1/documents/{document_id}").status_code == 204
    assert client.get(f"/api/v1/jobs/{job_id}").status_code == 404
