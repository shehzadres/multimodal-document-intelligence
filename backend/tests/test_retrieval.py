def upload_and_extract(client, filename, text):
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


def test_chunk_index_and_hybrid_search_with_page_citations(client):
    document_id = upload_and_extract(
        client,
        "annual-report.pdf",
        "The annual report states that total revenue reached 42000 dollars in 2025. "
        "Operating costs were 12000 dollars and net profit was 30000 dollars. "
        "The company operates in Karachi and provides document analytics services.",
    )
    indexed = client.post(f"/api/v1/documents/{document_id}/index")
    assert indexed.status_code == 200, indexed.text
    assert indexed.json()["indexed_chunks"] >= 1

    response = client.post(
        f"/api/v1/documents/{document_id}/search",
        json={"query": "total revenue 2025", "limit": 5},
    )
    assert response.status_code == 200, response.text
    result = response.json()["results"][0]
    assert result["page_number"] == 1
    assert "42000" in result["text"]
    assert result["score"] > 0
    assert result["bbox"] is not None


def test_answer_returns_evidence_citations_and_refuses_unsupported_questions(client):
    document_id = upload_and_extract(
        client,
        "finance.pdf",
        "The annual report states that total revenue reached 42000 dollars in 2025. "
        "Operating costs were 12000 dollars and net profit was 30000 dollars.",
    )
    assert client.post(f"/api/v1/documents/{document_id}/index").status_code == 200

    supported = client.post(
        f"/api/v1/documents/{document_id}/ask",
        json={"question": "What was total revenue in 2025?"},
    )
    assert supported.status_code == 200, supported.text
    body = supported.json()
    assert body["insufficient_evidence"] is False
    assert body["citations"]
    assert body["citations"][0]["page_number"] == 1
    assert "42000" in body["answer"]

    unsupported = client.post(
        f"/api/v1/documents/{document_id}/ask",
        json={"question": "Who won the football world cup in 1998?"},
    )
    assert unsupported.status_code == 200
    assert unsupported.json()["insufficient_evidence"] is True
    assert unsupported.json()["citations"] == []


def test_index_requires_extraction_and_is_idempotent(client):
    import pymupdf

    pdf = pymupdf.open()
    pdf.new_page()
    payload = pdf.tobytes()
    pdf.close()
    uploaded = client.post("/api/v1/documents", files={"file": ("blank.pdf", payload, "application/pdf")})
    document_id = uploaded.json()["id"]
    missing = client.post(f"/api/v1/documents/{document_id}/index")
    assert missing.status_code == 409
    client.post(f"/api/v1/documents/{document_id}/extract?use_ocr=false")
    first = client.post(f"/api/v1/documents/{document_id}/index")
    second = client.post(f"/api/v1/documents/{document_id}/index")
    assert first.json()["indexed_chunks"] == second.json()["indexed_chunks"]


def test_reextraction_invalidates_previous_chunks(client):
    document_id = upload_and_extract(
        client,
        "refresh.pdf",
        "The first report contains a unique value of 13579.",
    )
    assert client.post(f"/api/v1/documents/{document_id}/index").status_code == 200

    refreshed = client.post(f"/api/v1/documents/{document_id}/extract?use_ocr=false")
    assert refreshed.status_code == 200
    stale_search = client.post(
        f"/api/v1/documents/{document_id}/search",
        json={"query": "unique value 13579"},
    )
    assert stale_search.status_code == 409


def test_postgres_vector_distance_comparator_compiles():
    from sqlalchemy import select
    from sqlalchemy.dialects import postgresql

    from app.models import DocumentChunk

    statement = select(DocumentChunk.embedding_vector.cosine_distance([0.0] * 256))
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "<=>" in sql
