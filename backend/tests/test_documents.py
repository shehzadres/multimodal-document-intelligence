from app.core.config import Settings


def test_liveness(client):
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readiness(client):
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["database"] == "connected"


def test_upload_and_list_pdf(client, valid_pdf):
    response = client.post("/api/v1/documents", files={"file": ("annual-report.pdf", valid_pdf, "application/pdf")})
    assert response.status_code == 201, response.text
    document = response.json()
    assert document["original_filename"] == "annual-report.pdf"
    assert document["page_count"] == 1
    assert document["status"] == "uploaded"
    assert document["extraction_status"] == "pending"
    assert len(document["sha256"]) == 64

    listing = client.get("/api/v1/documents")
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert listing.json()["items"][0]["id"] == document["id"]


def test_sanitizes_client_filename(client, valid_pdf):
    response = client.post("/api/v1/documents", files={"file": ("..\\\\private\\\\report.pdf", valid_pdf, "application/pdf")})
    assert response.status_code == 201
    assert response.json()["original_filename"] == "report.pdf"


def test_rejects_non_pdf_extension(client, valid_pdf):
    response = client.post("/api/v1/documents", files={"file": ("report.txt", valid_pdf, "text/plain")})
    assert response.status_code == 415


def test_rejects_fake_pdf(client):
    response = client.post("/api/v1/documents", files={"file": ("fake.pdf", b"not a pdf", "application/pdf")})
    assert response.status_code == 415


def test_rejects_malformed_pdf(client):
    response = client.post("/api/v1/documents", files={"file": ("broken.pdf", b"%PDF-1.7 this is not a document", "application/pdf")})
    assert response.status_code == 422
    assert client.get("/api/v1/documents").json()["total"] == 0


def test_rejects_oversized_pdf(client, tmp_path, monkeypatch):
    import app.services.storage as storage
    limited = Settings(storage_root=tmp_path / "uploads", max_upload_bytes=1024)
    monkeypatch.setattr(storage, "get_settings", lambda: limited)
    payload = b"%PDF-1.7" + (b"x" * 2048)
    response = client.post("/api/v1/documents", files={"file": ("large.pdf", payload, "application/pdf")})
    assert response.status_code == 413


def test_rejects_pdf_over_page_limit(client, two_page_pdf, monkeypatch):
    import app.api.documents as documents_api
    limited = Settings(max_pdf_pages=1)
    monkeypatch.setattr(documents_api, "get_settings", lambda: limited)
    response = client.post("/api/v1/documents", files={"file": ("many-pages.pdf", two_page_pdf, "application/pdf")})
    assert response.status_code == 413


def test_rejects_invalid_pagination(client):
    assert client.get("/api/v1/documents?limit=0").status_code == 422
    assert client.get("/api/v1/documents?offset=-1").status_code == 422


def test_get_and_delete_document(client, valid_pdf):
    uploaded = client.post("/api/v1/documents", files={"file": ("remove-me.pdf", valid_pdf, "application/pdf")}).json()
    document_id = uploaded["id"]
    assert client.get(f"/api/v1/documents/{document_id}").status_code == 200
    assert client.delete(f"/api/v1/documents/{document_id}").status_code == 204
    assert client.get(f"/api/v1/documents/{document_id}").status_code == 404


def test_missing_document_returns_404(client):
    response = client.get("/api/v1/documents/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404



def test_rejects_pdf_with_active_javascript_action():
    import pymupdf
    import pytest
    from fastapi import HTTPException
    from app.api.documents import reject_active_pdf_features

    pdf = pymupdf.open()
    pdf.new_page()
    pdf.xref_set_key(pdf.pdf_catalog(), "OpenAction", "<< /S /JavaScript /JS (app.alert(1)) >>")
    with pytest.raises(HTTPException) as error:
        reject_active_pdf_features(pdf)
    assert error.value.status_code == 422
    pdf.close()
