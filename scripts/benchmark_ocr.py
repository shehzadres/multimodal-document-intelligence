from __future__ import annotations

import json
import re
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFont

BACKEND = Path(__file__).resolve().parents[1] / "backend"
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))

from app.adapters.ocr import PaddleOCRProvider, TesseractOCRProvider
from app.core.config import get_settings


GROUND_TRUTH = "MULTIMODAL DOCUMENT INTELLIGENCE\nPHASE TWO OCR BENCHMARK\nTOTAL RECORDS 42000\nEVIDENCE PAGE NUMBER ONE"


def tokens(value: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", value.lower())


def score(expected: str, actual: str) -> dict:
    reference = Counter(tokens(expected))
    predicted = Counter(tokens(actual))
    overlap = sum((reference & predicted).values())
    expected_count = sum(reference.values())
    predicted_count = sum(predicted.values())
    precision = overlap / predicted_count if predicted_count else 0.0
    recall = overlap / expected_count if expected_count else 0.0
    return {
        "token_precision": round(precision, 4),
        "token_recall": round(recall, 4),
        "token_f1": round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0,
        "matched_tokens": overlap,
        "expected_tokens": expected_count,
        "recognized_tokens": predicted_count,
    }


def make_pdf() -> bytes:
    image = Image.new("RGB", (1800, 1100), "white")
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("arial.ttf", 82)
    except OSError:
        font = ImageFont.load_default()
    y = 150
    for line in GROUND_TRUTH.splitlines():
        draw.text((100, y), line, fill="black", font=font)
        y += 190
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    page.insert_image(page.rect, stream=buffer.getvalue())
    payload = doc.tobytes()
    doc.close()
    return payload


def main() -> None:
    settings = get_settings()
    providers = [
        TesseractOCRProvider(settings.tesseract_cmd, settings.ocr_language),
        PaddleOCRProvider("en"),
    ]
    pdf_bytes = make_pdf()
    results = []
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
        page = pdf[0]
        for provider in providers:
            entry = {"engine": provider.name}
            if not provider.is_available():
                entry.update({"status": "unavailable", "reason": "Optional OCR runtime or package is not installed."})
                results.append(entry)
                continue
            try:
                started = time.perf_counter()
                output = provider.recognize(page, dpi=settings.ocr_dpi)
                elapsed = time.perf_counter() - started
                entry.update({
                    "status": "completed",
                    "latency_seconds": round(elapsed, 3),
                    "recognized_text": output.text,
                    "blocks": len(output.blocks),
                    **score(GROUND_TRUTH, output.text),
                })
            except Exception as exc:
                entry.update({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
            results.append(entry)

    report = {
        "benchmark": "Phase 2 synthetic scanned-page OCR smoke benchmark",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "method": "One locally generated raster PDF page; token overlap against known text. This is a smoke benchmark, not a representative accuracy study.",
        "settings": {"dpi": settings.ocr_dpi, "language": settings.ocr_language},
        "results": results,
    }
    output_path = ROOT / "ml" / "evaluation" / "ocr-benchmark-phase2.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"\nSaved: {output_path}")


if __name__ == "__main__":
    main()



