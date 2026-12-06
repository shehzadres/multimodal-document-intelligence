from __future__ import annotations

import re
from statistics import median

import pymupdf


def markdown_table(rows: list[list[str]]) -> str:
    cleaned = [[str(cell or "").strip().replace("|", "\\|").replace("\n", " ") for cell in row] for row in rows]
    if not cleaned:
        return ""
    width = max(len(row) for row in cleaned)
    normalized = [row + [""] * (width - len(row)) for row in cleaned]
    header = normalized[0]
    body = normalized[1:] or [[""] * width]
    return "\n".join([
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * width) + " |",
        *["| " + " | ".join(row) + " |" for row in body],
    ])


def _group_ocr_words(blocks: list[dict]) -> list[list[dict]]:
    words = []
    for block in blocks:
        for word in block.get("metadata", {}).get("words", []):
            if word.get("text", "").strip():
                words.append(word)
    if not words:
        return []
    words.sort(key=lambda word: ((word["bbox"][1] + word["bbox"][3]) / 2, word["bbox"][0]))
    heights = [max(1.0, word["bbox"][3] - word["bbox"][1]) for word in words]
    tolerance = max(3.0, median(heights) * 0.65)
    rows: list[list[dict]] = []
    centers: list[float] = []
    for word in words:
        center = (word["bbox"][1] + word["bbox"][3]) / 2
        match = next((index for index, value in enumerate(centers) if abs(value - center) <= tolerance), None)
        if match is None:
            rows.append([word])
            centers.append(center)
        else:
            rows[match].append(word)
            centers[match] = sum((item["bbox"][1] + item["bbox"][3]) / 2 for item in rows[match]) / len(rows[match])
    for row in rows:
        row.sort(key=lambda word: word["bbox"][0])
    return rows


def reconstruct_scanned_tables(blocks: list[dict]) -> list[dict]:
    rows = _group_ocr_words(blocks)
    if len(rows) < 2:
        return []
    heights = [max(1.0, word["bbox"][3] - word["bbox"][1]) for row in rows for word in row]
    gap_threshold = max(8.0, median(heights) * 1.7)
    structured = []
    for row in rows:
        cells = []
        current = []
        previous_right = None
        for word in row:
            left = word["bbox"][0]
            if current and previous_right is not None and left - previous_right > gap_threshold:
                cells.append(" ".join(item["text"] for item in current))
                current = []
            current.append(word)
            previous_right = word["bbox"][2]
        if current:
            cells.append(" ".join(item["text"] for item in current))
        structured.append(cells)
    column_count = max(map(len, structured))
    if column_count < 2:
        return []
    aligned = [row for row in structured if len(row) >= 2]
    if len(aligned) < 2:
        return []
    matrix = [row + [""] * (column_count - len(row)) for row in aligned]
    relevant = [word for row in rows for word in row]
    bbox = [
        min(word["bbox"][0] for word in relevant),
        min(word["bbox"][1] for word in relevant),
        max(word["bbox"][2] for word in relevant),
        max(word["bbox"][3] for word in relevant),
    ]
    return [{
        "type": "table",
        "text": "\n".join(" | ".join(row) for row in matrix),
        "bbox": [round(value, 2) for value in bbox],
        "source": "ocr",
        "confidence": None,
        "metadata": {
            "rows": matrix,
            "row_count": len(matrix),
            "column_count": column_count,
            "markdown": markdown_table(matrix),
            "extraction_method": "ocr_word_alignment",
            "confidence_note": "OCR-derived table structure is heuristic; verify cell boundaries against the source image.",
        },
    }]


def detect_vector_chart(page) -> dict | None:
    drawings = page.get_drawings()
    text = page.get_text("text", sort=True)
    numeric_labels = re.findall(r"\b\d+(?:[.,]\d+)?%?\b", text)
    chart_terms = ("chart", "graph", "figure", "series", "axis", "trend")
    term_hits = [term for term in chart_terms if term in text.lower()]
    if len(drawings) < 8 or len(numeric_labels) < 4 or (len(drawings) < 14 and not term_hits):
        return None
    rectangles = [drawing.get("rect") for drawing in drawings if drawing.get("rect")]
    if not rectangles:
        return None
    bbox = [
        round(min(rect.x0 for rect in rectangles), 2),
        round(min(rect.y0 for rect in rectangles), 2),
        round(max(rect.x1 for rect in rectangles), 2),
        round(max(rect.y1 for rect in rectangles), 2),
    ]
    chart_rect = pymupdf.Rect(bbox)
    chart_rect.x0 = max(page.rect.x0, chart_rect.x0 - 18)
    chart_rect.y0 = max(page.rect.y0, chart_rect.y0 - 18)
    chart_rect.x1 = min(page.rect.x1, chart_rect.x1 + 18)
    chart_rect.y1 = min(page.rect.y1, chart_rect.y1 + 18)
    linked_text = page.get_text("text", clip=chart_rect, sort=True).strip()
    return {
        "type": "chart",
        "text": "",
        "bbox": bbox,
        "source": "layout",
        "confidence": None,
        "metadata": {
            "visual_kind": "vector_chart_candidate",
            "page_vector_drawing_count": len(drawings),
            "numeric_label_count": len(numeric_labels),
            "nearby_terms": term_hits,
            "linked_text_context": linked_text[:1200],
            "interpretation": "Heuristic chart candidate; values and series have not been interpreted.",
        },
    }


def classify_visual(page, image_block: dict) -> dict:
    nearby = page.get_text("text", clip=page.rect)[:12000].lower()
    chart_terms = ("figure", "chart", "graph", "axis", "series", "revenue", "percentage", "trend")
    term_hits = [term for term in chart_terms if term in nearby]
    drawings = page.get_drawings()
    intersecting = sum(1 for drawing in drawings if drawing.get("rect") and drawing["rect"].intersects(page.rect))
    numeric_labels = len(re.findall(r"\b\d+(?:[.,]\d+)?%?\b", nearby))
    rect = pymupdf.Rect(image_block.get("bbox", [0, 0, 0, 0]))
    rect.x0 = max(page.rect.x0, rect.x0 - 18)
    rect.y0 = max(page.rect.y0, rect.y0 - 18)
    rect.x1 = min(page.rect.x1, rect.x1 + 18)
    rect.y1 = min(page.rect.y1, rect.y1 + 18)
    linked_text = page.get_text("text", clip=rect, sort=True).strip()
    score = min(1.0, len(term_hits) * 0.12 + min(intersecting, 20) * 0.015 + min(numeric_labels, 12) * 0.025)
    return {
        **image_block,
        "metadata": {
            **image_block.get("metadata", {}),
            "visual_kind": "chart_candidate" if score >= 0.35 else "image",
            "chart_candidate_score": round(score, 3),
            "chart_signals": {
                "nearby_terms": term_hits,
                "page_vector_drawing_count": intersecting,
                "numeric_label_count": numeric_labels,
            },
            "linked_text_context": linked_text[:1200],
            "interpretation": "Heuristic candidate only; no chart values are inferred from pixels.",
        },
    }
