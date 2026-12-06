from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from typing import Protocol

import pymupdf


@dataclass
class OCRResult:
    text: str
    blocks: list[dict]
    engine: str


class OCRProvider(Protocol):
    name: str

    def is_available(self) -> bool: ...
    def recognize(self, page: pymupdf.Page, dpi: int = 180) -> OCRResult: ...


class OCRUnavailable(RuntimeError):
    pass


class TesseractOCRProvider:
    name = "tesseract"

    def __init__(self, command: str | None = None, language: str = "eng"):
        self.command = command
        self.language = language

    def _module(self):
        try:
            import pytesseract
            from PIL import Image
        except ImportError as exc:
            raise OCRUnavailable("Install the OCR dependencies with pip install pytesseract Pillow") from exc
        if self.command:
            pytesseract.pytesseract.tesseract_cmd = self.command
        return pytesseract, Image

    def is_available(self) -> bool:
        try:
            pytesseract, _ = self._module()
            pytesseract.get_tesseract_version()
            return True
        except Exception:
            return False

    def recognize(self, page: pymupdf.Page, dpi: int = 180) -> OCRResult:
        return self._recognize(page, dpi=dpi, clip=None)

    def recognize_region(self, page: pymupdf.Page, rect: pymupdf.Rect, dpi: int = 180) -> OCRResult:
        clip = pymupdf.Rect(rect) & page.rect
        if clip.is_empty or clip.is_infinite:
            return OCRResult("", [], self.name)
        return self._recognize(page, dpi=dpi, clip=clip)

    def _recognize(self, page: pymupdf.Page, dpi: int, clip: pymupdf.Rect | None) -> OCRResult:
        pytesseract, Image = self._module()
        try:
            pytesseract.get_tesseract_version()
        except Exception as exc:
            raise OCRUnavailable(
                "Tesseract OCR engine is not installed or configured. Install Tesseract OCR and set TESSERACT_CMD if needed."
            ) from exc

        pixmap = page.get_pixmap(dpi=dpi, alpha=False, clip=clip)
        with Image.open(BytesIO(pixmap.tobytes("png"))) as image:
            data = pytesseract.image_to_data(
                image, lang=self.language, output_type=pytesseract.Output.DICT,
                config="--oem 3 --psm 3",
            )

        origin_x = clip.x0 if clip is not None else page.rect.x0
        origin_y = clip.y0 if clip is not None else page.rect.y0
        scale_x = (clip.width if clip is not None else page.rect.width) / max(pixmap.width, 1)
        scale_y = (clip.height if clip is not None else page.rect.height) / max(pixmap.height, 1)
        lines: dict[tuple[int, int, int], list[int]] = {}
        for index, word in enumerate(data["text"]):
            if str(word).strip():
                key = (data["block_num"][index], data["par_num"][index], data["line_num"][index])
                lines.setdefault(key, []).append(index)

        blocks = []
        for indexes in lines.values():
            text = " ".join(str(data["text"][i]).strip() for i in indexes).strip()
            if not text:
                continue
            word_records = []
            for index in indexes:
                left = origin_x + data["left"][index] * scale_x
                top = origin_y + data["top"][index] * scale_y
                right = left + data["width"][index] * scale_x
                bottom = top + data["height"][index] * scale_y
                word_records.append({
                    "text": str(data["text"][index]).strip(),
                    "bbox": [round(left, 2), round(top, 2), round(right, 2), round(bottom, 2)],
                    "confidence": float(data["conf"][index]) if float(data["conf"][index]) >= 0 else None,
                })
            left = min(word["bbox"][0] for word in word_records)
            top = min(word["bbox"][1] for word in word_records)
            right = max(word["bbox"][2] for word in word_records)
            bottom = max(word["bbox"][3] for word in word_records)
            confidence_values = [word["confidence"] for word in word_records if word["confidence"] is not None]
            blocks.append({
                "type": "ocr_text", "text": text,
                "bbox": [round(left, 2), round(top, 2), round(right, 2), round(bottom, 2)],
                "source": "ocr",
                "confidence": round(sum(confidence_values) / len(confidence_values), 2) if confidence_values else None,
                "metadata": {"line": len(blocks) + 1, "words": word_records},
            })
        return OCRResult("\n".join(block["text"] for block in blocks), blocks, self.name)


class PaddleOCRProvider:
    name = "paddleocr"

    def __init__(self, language: str = "en"):
        self.language = language
        self._engine = None

    def is_available(self) -> bool:
        try:
            import paddleocr
            return True
        except ImportError:
            return False

    def recognize(self, page: pymupdf.Page, dpi: int = 180) -> OCRResult:
        try:
            import numpy as np
            from PIL import Image
            from paddleocr import PaddleOCR
        except ImportError as exc:
            raise OCRUnavailable("PaddleOCR is optional. Install it using requirements-ocr-paddle.txt.") from exc

        if self._engine is None:
            try:
                self._engine = PaddleOCR(use_angle_cls=False, lang=self.language, show_log=False)
            except TypeError:
                self._engine = PaddleOCR(use_textline_orientation=False, lang=self.language)

        pixmap = page.get_pixmap(dpi=dpi, alpha=False)
        image = np.asarray(Image.open(BytesIO(pixmap.tobytes("png"))).convert("RGB"))
        raw = self._engine.ocr(image, cls=False)
        blocks = []
        for item in (raw[0] if raw and isinstance(raw[0], list) else raw) or []:
            if not item or len(item) < 2:
                continue
            points, details = item[0], item[1]
            text, confidence = details[0], float(details[1])
            xs = [float(point[0]) for point in points]
            ys = [float(point[1]) for point in points]
            blocks.append({
                "type": "ocr_text", "text": text,
                "bbox": [min(xs) / image.shape[1] * page.rect.width,
                         min(ys) / image.shape[0] * page.rect.height,
                         max(xs) / image.shape[1] * page.rect.width,
                         max(ys) / image.shape[0] * page.rect.height],
                "source": "ocr", "confidence": round(confidence * 100, 2), "metadata": {},
            })
        return OCRResult("\n".join(block["text"] for block in blocks), blocks, self.name)
