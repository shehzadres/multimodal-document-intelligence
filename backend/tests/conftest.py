from io import BytesIO

import pymupdf as fitz
import pytest
from PIL import Image, ImageDraw, ImageFont
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app
from app.core.config import Settings
import app.services.storage as storage


@pytest.fixture()
def client(tmp_path, monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    def override_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    test_settings = Settings(database_url="sqlite://", storage_root=tmp_path / "uploads")
    monkeypatch.setattr(storage, "get_settings", lambda: test_settings)
    app.dependency_overrides[get_db] = override_db
    app.state.test_session_factory = TestingSession
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture()
def valid_pdf():
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Phase one upload test")
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture()
def two_page_pdf():
    doc = fitz.open()
    doc.new_page()
    doc.new_page()
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture()
def mixed_source_pdf():
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((60, 70), "Digital text layer contains enough readable words for classification.")
    image = Image.new("RGB", (900, 500), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("arial.ttf", 48)
    draw.text((35, 150), "SCANNED REGION", fill="black", font=font)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    page.insert_image(fitz.Rect(60, 180, 540, 446), stream=buffer.getvalue())
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture()
def scanned_pdf():
    image = Image.new("RGB", (1600, 2200), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("arial.ttf", 88)
    draw.text((100, 180), "SCANNED REPORT", fill="black", font=font)
    draw.text((100, 360), "TOTAL REVENUE 42000", fill="black", font=font)
    draw.text((100, 540), "PAGE NUMBER 1", fill="black", font=font)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_image(page.rect, stream=buffer.getvalue())
    data = doc.tobytes()
    doc.close()
    return data
