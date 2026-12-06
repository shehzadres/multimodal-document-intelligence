from pathlib import Path
from uuid import UUID

import pymupdf
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.adapters.ocr import OCRUnavailable, TesseractOCRProvider
from app.core.config import get_settings
from app.models import Document, PageExtraction, DocumentChunk
from app.services.multimodal import classify_visual, detect_vector_chart, reconstruct_scanned_tables, markdown_table


def _bbox(rect) -> list[float]:
    return [round(float(value), 2) for value in rect]


def _text_from_block(block: dict) -> str:
    lines = []
    for line in block.get("lines", []):
        value = "".join(span.get("text", "") for span in line.get("spans", []))
        if value.strip():
            lines.append(value.strip())
    return "\n".join(lines).strip()


def _extract_native_blocks(page: pymupdf.Page) -> tuple[list[dict], list[dict], str]:
    raw = page.get_text("dict", sort=True)
    blocks = []
    figures = []
    texts = []
    for item in raw.get("blocks", []):
        rect = item.get("bbox", [0, 0, 0, 0])
        if item.get("type") == 0:
            value = _text_from_block(item)
            if value:
                texts.append(value)
                blocks.append({
                    "type": "paragraph", "text": value, "bbox": _bbox(rect),
                    "source": "native", "confidence": None, "metadata": {},
                })
        elif item.get("type") == 1:
            figure = {
                "type": "figure", "text": "", "bbox": _bbox(rect),
                "source": "native", "confidence": None,
                "metadata": {"width": item.get("width"), "height": item.get("height"), "extension": item.get("ext"), "xref": item.get("xref")},
            }
            figure = classify_visual(page, figure)
            figures.append(figure)
            blocks.append(figure)

    tables = []
    try:
        found = page.find_tables()
        for index, table in enumerate(found.tables):
            rows = table.extract()
            cells = [" | ".join(str(cell or "").strip() for cell in row) for row in rows]
            text = "\n".join(cells).strip()
            if text:
                tables.append({
                    "type": "table", "text": text, "bbox": _bbox(table.bbox),
                    "source": "native", "confidence": None,
                    "metadata": {
                        "rows": [[str(cell or "").strip() for cell in row] for row in rows],
                        "row_count": len(rows), "column_count": max((len(row) for row in rows), default=0),
                        "table_index": index, "markdown": markdown_table(rows),
                        "extraction_method": "pymupdf_find_tables",
                    },
                })
    except (AttributeError, RuntimeError, ValueError):
        pass

    blocks.extend(tables)
    vector_chart = detect_vector_chart(page)
    if vector_chart:
        blocks.append(vector_chart)
    return blocks, figures, "\n\n".join(texts)


def classify_page(native_text: str, image_coverage: float, has_images: bool) -> str:
    visible_chars = len("".join(native_text.split()))
    if visible_chars >= 30:
        return "mixed" if image_coverage >= 0.20 else "digital"
    if has_images or image_coverage >= 0.02:
        return "scanned"
    return "blank" if visible_chars == 0 else "digital"


def extract_document(db: Session, document_id: UUID, use_ocr: bool = True) -> dict:
    document = db.get(Document, document_id)
    if document is None:
        raise LookupError("Document not found")
    path = Path(document.storage_path).resolve()
    if not path.is_file():
        raise FileNotFoundError("Stored PDF is missing")

    settings = get_settings()
    provider = TesseractOCRProvider(settings.tesseract_cmd, settings.ocr_language)
    results = []
    all_warnings = []

    with pymupdf.open(path) as pdf:
        if pdf.is_encrypted:
            raise ValueError("Password-protected PDFs are not supported")
        if pdf.page_count != document.page_count:
            raise ValueError("Stored PDF page count no longer matches document metadata")

        for index, page in enumerate(pdf):
            blocks, figures, native_text = _extract_native_blocks(page)
            page_area = max(float(page.rect.width * page.rect.height), 1.0)
            image_area = sum(
                max(float(rect.width * rect.height), 0.0)
                for image in page.get_images(full=True)
                for rect in page.get_image_rects(image[0])
            )
            coverage = min(image_area / page_area, 1.0)
            has_images = bool(page.get_images(full=True)) or bool(figures)
            page_type = classify_page(native_text, coverage, has_images)
            warnings = []
            ocr_status = "not_needed"
            ocr_engine = None
            extracted_text = native_text

            if use_ocr and page_type == "mixed":
                image_rects = []
                for image in page.get_images(full=True):
                    for rect in page.get_image_rects(image[0]):
                        clipped = pymupdf.Rect(rect) & page.rect
                        if clipped.is_empty or clipped.is_infinite:
                            continue
                        if any(clipped.intersects(existing) and abs(clipped.get_area() - existing.get_area()) < 1 for existing in image_rects):
                            continue
                        image_rects.append(clipped)
                if image_rects and provider.is_available() and hasattr(provider, "recognize_region"):
                    for image_index, rect in enumerate(image_rects):
                        try:
                            region_result = provider.recognize_region(page, rect, dpi=settings.ocr_dpi)
                            for block in region_result.blocks:
                                block.setdefault("metadata", {})["image_region_index"] = image_index
                                block["metadata"]["region_bbox"] = _bbox(rect)
                            blocks.extend(region_result.blocks)
                            if region_result.text:
                                extracted_text = (extracted_text + "\n\n" + region_result.text).strip()
                            ocr_status = "completed"
                            ocr_engine = region_result.engine
                        except OCRUnavailable as exc:
                            warnings.append(str(exc))
                elif image_rects:
                    ocr_status = "unavailable"
                    warnings.append("Selective OCR for embedded image regions is unavailable with the configured OCR provider.")
            elif use_ocr and page_type == "scanned":
                if provider.is_available():
                    try:
                        ocr_result = provider.recognize(page, dpi=settings.ocr_dpi)
                        extracted_text = ocr_result.text
                        blocks.extend(ocr_result.blocks)
                        ocr_status = "completed"
                        ocr_engine = ocr_result.engine
                    except OCRUnavailable as exc:
                        ocr_status = "unavailable"
                        warnings.append(str(exc))
                else:
                    ocr_status = "unavailable"
                    warnings.append("Tesseract OCR engine is unavailable; install it to process scanned pages.")
            elif page_type == "scanned" and not use_ocr:
                ocr_status = "skipped"

            if use_ocr and any(block.get("source") == "ocr" for block in blocks):
                blocks.extend(reconstruct_scanned_tables(blocks))
            if warnings:
                all_warnings.extend(f"Page {index + 1}: {warning}" for warning in warnings)

            results.append({
                "page_number": index + 1,
                "page_type": page_type,
                "extracted_text": extracted_text,
                "blocks": blocks,
                "word_count": len(extracted_text.split()),
                "character_count": len(extracted_text),
                "image_coverage": round(coverage, 4),
                "ocr_status": ocr_status,
                "ocr_engine": ocr_engine,
                "warnings": warnings,
            })

    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
    db.execute(delete(PageExtraction).where(PageExtraction.document_id == document_id))
    for item in results:
        db.add(PageExtraction(document_id=document_id, **item))
    document.extraction_status = "completed_with_warnings" if all_warnings else "completed"
    document.status = "extracted"
    db.commit()
    persisted_pages = db.scalars(
        select(PageExtraction).where(PageExtraction.document_id == document_id).order_by(PageExtraction.page_number)
    ).all()

    return {
        "document_id": document.id,
        "filename": document.original_filename,
        "status": document.extraction_status,
        "page_count": document.page_count,
        "extracted_pages": len(persisted_pages),
        "total_words": sum(page.word_count for page in persisted_pages),
        "pages": persisted_pages,
        "warnings": all_warnings,
    }


def get_document_extraction(db: Session, document_id: UUID) -> dict:
    document = db.get(Document, document_id)
    if document is None:
        raise LookupError("Document not found")
    pages = db.scalars(
        select(PageExtraction).where(PageExtraction.document_id == document_id).order_by(PageExtraction.page_number)
    ).all()
    return {
        "document_id": document.id,
        "filename": document.original_filename,
        "status": document.extraction_status,
        "page_count": document.page_count,
        "extracted_pages": len(pages),
        "total_words": sum(page.word_count for page in pages),
        "pages": pages,
        "warnings": [f"Page {page.page_number}: {warning}" for page in pages for warning in page.warnings],
    }
