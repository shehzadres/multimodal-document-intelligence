import csv
import io
from types import SimpleNamespace


def upload_extract(client, filename, text):
    import pymupdf

    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_textbox((60, 60, 540, 740), text, fontsize=11)
    payload = pdf.tobytes()
    pdf.close()
    uploaded = client.post("/api/v1/documents", files={"file": (filename, payload, "application/pdf")})
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()["id"]
    extracted = client.post(f"/api/v1/documents/{document_id}/extract?use_ocr=false")
    assert extracted.status_code == 200, extracted.text
    return document_id


def test_comparison_detects_changed_text_and_exports(client):
    before = upload_extract(client, "report-v1.pdf",
        "ANNUAL REPORT\nTotal revenue was 42000 dollars.\nOperating costs were 12000 dollars.")
    after = upload_extract(client, "report-v2.pdf",
        "ANNUAL REPORT\nTotal revenue was 48000 dollars.\nOperating costs were 12000 dollars.")
    response = client.post(f"/api/v1/documents/{before}/compare/{after}")
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["summary"]["total_changes"] >= 1
    assert any("42000" in str(item["before"]) and "48000" in str(item["after"]) for item in report["text_changes"])
    assert report["documents"]["before"]["filename"] == "report-v1.pdf"

    export = client.post(f"/api/v1/documents/{before}/compare/{after}/export", json={"format": "csv"})
    assert export.status_code == 200
    assert "text/csv" in export.headers["content-type"]
    rows = list(csv.reader(io.StringIO(export.text)))
    assert rows[0][0] == "change_id"
    assert any("42000" in row[6] and "48000" in row[7] for row in rows[1:])


def test_comparison_requires_extracted_documents_and_distinct_ids(client):
    import pymupdf

    pdf = pymupdf.open()
    pdf.new_page()
    payload = pdf.tobytes()
    pdf.close()
    uploaded = client.post("/api/v1/documents", files={"file": ("empty.pdf", payload, "application/pdf")})
    document_id = uploaded.json()["id"]
    not_ready = client.post(f"/api/v1/documents/{document_id}/compare/{document_id}")
    assert not_ready.status_code == 409
    assert "different documents" in not_ready.json()["detail"]
    missing = client.post(f"/api/v1/documents/{document_id}/compare/00000000-0000-0000-0000-000000000000")
    assert missing.status_code == 404


def test_comparison_detects_structured_table_cell_changes():
    from app.services.comparison import _table_diff

    before = SimpleNamespace(page_number=1, blocks=[{
        "type": "table", "text": "Revenue | 42000", "bbox": [10, 10, 200, 80],
        "metadata": {"rows": [["Metric", "Value"], ["Revenue", "42000"]]},
    }])
    after = SimpleNamespace(page_number=2, blocks=[{
        "type": "table", "text": "Revenue | 48000", "bbox": [10, 10, 200, 80],
        "metadata": {"rows": [["Metric", "Value"], ["Revenue", "48000"]]},
    }])
    changes = _table_diff([before], [after])
    assert len(changes) == 1
    assert any(cell["before"] == "42000" and cell["after"] == "48000" for cell in changes[0]["cells"])


def test_comparison_export_can_filter_selected_change_ids(client):
    before = upload_extract(client, "select-v1.pdf", "REPORT\nRevenue 42000.\nCosts 10000.")
    after = upload_extract(client, "select-v2.pdf", "REPORT\nRevenue 48000.\nCosts 11000.")
    report = client.post(f"/api/v1/documents/{before}/compare/{after}").json()
    chosen = report["text_changes"][0]["id"]
    response = client.post(f"/api/v1/documents/{before}/compare/{after}/export",
                           json={"format": "json", "change_ids": [chosen]})
    assert response.status_code == 200
    payload = response.json()
    assert sum(len(payload[key]) for key in ("text_changes", "table_changes", "section_changes")) == 1


def test_markdown_export_contains_provenance_and_limitations(client):
    before = upload_extract(client, "markdown-v1.pdf", "REPORT\nRevenue was 100.")
    after = upload_extract(client, "markdown-v2.pdf", "REPORT\nRevenue was 200.")
    response = client.post(f"/api/v1/documents/{before}/compare/{after}/export",
                           json={"format": "markdown"})
    assert response.status_code == 200
    assert "text/markdown" in response.headers["content-type"]
    assert "# Document comparison" in response.text
    assert "Method limitations" in response.text
    assert "markdown-v1.pdf" in response.text
