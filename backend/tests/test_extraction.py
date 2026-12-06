from app.adapters.ocr import TesseractOCRProvider
from app.services.extraction import classify_page


def test_page_classification():
    assert classify_page("A readable native text layer with enough characters.", 0.0, False) == "digital"
    assert classify_page("A readable native text layer with enough characters.", 0.45, True) == "mixed"
    assert classify_page("", 0.85, True) == "scanned"
    assert classify_page("", 0.0, False) == "blank"


def test_native_text_extraction_is_persisted(client, valid_pdf):
    uploaded = client.post("/api/v1/documents", files={"file": ("native.pdf", valid_pdf, "application/pdf")})
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()["id"]

    response = client.post(f"/api/v1/documents/{document_id}/extract?use_ocr=false")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["extracted_pages"] == 1
    assert "Phase one upload test" in payload["pages"][0]["extracted_text"]
    assert payload["pages"][0]["page_type"] == "digital"
    assert payload["pages"][0]["blocks"][0]["bbox"]
    assert payload["pages"][0]["blocks"][0]["source"] == "native"

    retrieved = client.get(f"/api/v1/documents/{document_id}/extraction")
    assert retrieved.status_code == 200
    assert retrieved.json()["pages"][0]["page_number"] == 1
    assert client.get(f"/api/v1/documents/{document_id}").json()["extraction_status"] == "completed"


def test_mixed_page_is_classified_and_native_content_retained(client, mixed_source_pdf):
    uploaded = client.post("/api/v1/documents", files={"file": ("mixed.pdf", mixed_source_pdf, "application/pdf")})
    document_id = uploaded.json()["id"]
    response = client.post(f"/api/v1/documents/{document_id}/extract?use_ocr=false")
    assert response.status_code == 200, response.text
    page = response.json()["pages"][0]
    assert page["page_type"] == "mixed"
    assert "Digital text layer" in page["extracted_text"]
    assert any(block["type"] == "figure" for block in page["blocks"])


def test_scanned_page_uses_tesseract_ocr(client, scanned_pdf):
    provider = TesseractOCRProvider(command=r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    if not provider.is_available():
        import pytest
        pytest.skip("Tesseract OCR runtime is not installed on this machine")

    uploaded = client.post("/api/v1/documents", files={"file": ("scan.pdf", scanned_pdf, "application/pdf")})
    document_id = uploaded.json()["id"]
    response = client.post(f"/api/v1/documents/{document_id}/extract")
    assert response.status_code == 200, response.text
    page = response.json()["pages"][0]
    assert page["page_type"] == "scanned"
    assert page["ocr_status"] == "completed"
    assert page["ocr_engine"] == "tesseract"
    assert "SCANNED REPORT" in page["extracted_text"].upper()
    assert "\n" in page["extracted_text"]
    assert any(block["source"] == "ocr" and block["bbox"] for block in page["blocks"])


def test_extraction_is_idempotent(client, valid_pdf):
    uploaded = client.post("/api/v1/documents", files={"file": ("repeat.pdf", valid_pdf, "application/pdf")})
    document_id = uploaded.json()["id"]
    first = client.post(f"/api/v1/documents/{document_id}/extract?use_ocr=false")
    second = client.post(f"/api/v1/documents/{document_id}/extract?use_ocr=false")
    assert first.status_code == second.status_code == 200
    assert client.get(f"/api/v1/documents/{document_id}/extraction").json()["extracted_pages"] == 1


def test_extraction_not_found_and_unprocessed(client):
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.post(f"/api/v1/documents/{missing}/extract").status_code == 404
    assert client.get(f"/api/v1/documents/{missing}/extraction").status_code == 404


def test_document_delete_also_removes_extraction(client, valid_pdf):
    uploaded = client.post("/api/v1/documents", files={"file": ("remove.pdf", valid_pdf, "application/pdf")})
    document_id = uploaded.json()["id"]
    assert client.post(f"/api/v1/documents/{document_id}/extract?use_ocr=false").status_code == 200
    assert client.delete(f"/api/v1/documents/{document_id}").status_code == 204
    assert client.get(f"/api/v1/documents/{document_id}/extraction").status_code == 404




def test_native_table_cells_and_markdown_are_preserved():
    import pymupdf
    from app.services.extraction import _extract_native_blocks

    document = pymupdf.open()
    page = document.new_page()
    page.draw_line((70, 100), (400, 100))
    page.draw_line((70, 130), (400, 130))
    page.draw_line((70, 160), (400, 160))
    page.draw_line((70, 100), (70, 160))
    page.draw_line((230, 100), (230, 160))
    page.draw_line((400, 100), (400, 160))
    page.insert_text((85, 120), "Name")
    page.insert_text((245, 120), "Amount")
    page.insert_text((85, 150), "Revenue")
    page.insert_text((245, 150), "42000")
    blocks, _, _ = _extract_native_blocks(page)
    tables = [block for block in blocks if block["type"] == "table"]
    document.close()

    assert tables
    assert tables[0]["metadata"]["rows"]
    assert tables[0]["metadata"]["row_count"] >= 2
    assert "|" in tables[0]["metadata"]["markdown"]


def test_scanned_table_reconstruction_uses_word_alignment():
    from app.services.multimodal import reconstruct_scanned_tables

    lines = []
    for row_index, row in enumerate([("Item", "Qty", "Price"), ("Pens", "3", "120"), ("Books", "2", "900")]):
        for col_index, value in enumerate(row):
            x = 50 + col_index * 120
            y = 80 + row_index * 30
            lines.append({
                "type": "ocr_text", "text": value,
                "bbox": [x, y, x + 35, y + 14], "source": "ocr", "confidence": 98,
                "metadata": {"words": [{"text": value, "bbox": [x, y, x + 35, y + 14], "confidence": 98}]},
            })

    tables = reconstruct_scanned_tables(lines)
    assert len(tables) == 1
    assert tables[0]["metadata"]["rows"] == [
        ["Item", "Qty", "Price"], ["Pens", "3", "120"], ["Books", "2", "900"]
    ]
    assert tables[0]["source"] == "ocr"
    assert "markdown" in tables[0]["metadata"]


def test_vector_chart_candidate_is_detected():
    import pymupdf
    from app.services.multimodal import detect_vector_chart

    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((80, 60), "Quarterly Revenue Chart 2024")
    for index in range(12):
        x = 80 + index * 25
        page.draw_line((x, 180), (x, 100 + (index % 5) * 12), color=(0, 0, 0))
        page.insert_text((x - 3, 205), str((index + 1) * 10), fontsize=7)
    candidate = detect_vector_chart(page)
    document.close()

    assert candidate is not None
    assert candidate["type"] == "chart"
    assert candidate["metadata"]["numeric_label_count"] >= 4
    assert "not been interpreted" in candidate["metadata"]["interpretation"]


def test_visual_crop_endpoint_returns_png(client, mixed_source_pdf):
    uploaded = client.post("/api/v1/documents", files={"file": ("visual.pdf", mixed_source_pdf, "application/pdf")})
    document_id = uploaded.json()["id"]
    extracted = client.post(f"/api/v1/documents/{document_id}/extract?use_ocr=false")
    assert extracted.status_code == 200, extracted.text
    page = extracted.json()["pages"][0]
    figure_index = next(index for index, block in enumerate(page["blocks"]) if block["type"] == "figure")

    response = client.get(f"/api/v1/documents/{document_id}/pages/1/visuals/{figure_index}")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "image/png"
    assert response.content.startswith(b"\x89PNG")
    assert client.get(f"/api/v1/documents/{document_id}/pages/1/visuals/{figure_index}?scale=4").status_code == 422


def test_mixed_page_selectively_ocr_embedded_image_regions(client, mixed_source_pdf):
    provider = TesseractOCRProvider(command=r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    if not provider.is_available():
        import pytest
        pytest.skip("Tesseract OCR runtime is not installed on this machine")

    uploaded = client.post("/api/v1/documents", files={"file": ("mixed-ocr.pdf", mixed_source_pdf, "application/pdf")})
    document_id = uploaded.json()["id"]
    response = client.post(f"/api/v1/documents/{document_id}/extract")
    assert response.status_code == 200, response.text
    page = response.json()["pages"][0]

    assert page["page_type"] == "mixed"
    assert page["ocr_status"] == "completed"
    assert "SCANNED REGION" in page["extracted_text"].upper()
    assert any(
        block["source"] == "ocr" and block["metadata"].get("image_region_index") == 0
        for block in page["blocks"]
    )
