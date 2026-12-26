"""
Shared pytest fixtures and programmatic PDF generators for comprehensive testing.
"""
import os
import tempfile
import uuid
from pathlib import Path

import fitz  # PyMuPDF
import pytest


@pytest.fixture
def isolated_app(tmp_path):
    """
    Create an isolated Flask app backed by a real temporary SQLite WAL database
    and temporary storage directories.
    """
    from app import create_app
    from app.config import TestingConfig
    from app.extensions import db, limiter

    class IsolatedConfig(TestingConfig):
        DATABASE_PATH = str(tmp_path / "test_pdf_system.db")
        UPLOAD_FOLDER = str(tmp_path / "uploads")
        TEMP_UPLOAD_FOLDER = str(tmp_path / "temp")
        PDF_CACHE_FOLDER = str(tmp_path / "cache")
        LOG_FILE = str(tmp_path / "logs" / "app.log")
        CSRF_ENABLED = True

        def validate(self) -> None:
            pass

    limiter.reset()
    application = create_app(IsolatedConfig())
    with application.app_context():
        yield application


@pytest.fixture
def isolated_client(isolated_app):
    return isolated_app.test_client()


def make_pdf(
    pages: list[str],
    rotate: int = 0,
    encrypt_password: str | None = None,
    image_only: bool = False,
) -> bytes:
    """Build a real PDF in memory using PyMuPDF."""
    doc = fitz.open()
    for text in pages:
        page = doc.new_page(width=612, height=792)
        if image_only:
            # Render a blank/colored pixmap with no text layer
            pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 100, 100), False)
            pix.clear_with(200)
            page.insert_image(fitz.Rect(50, 50, 250, 250), pixmap=pix)
        elif text:
            page.insert_text((72, 72), text, fontsize=11)
        if rotate:
            page.set_rotation(rotate)

    if encrypt_password:
        perm = fitz.PDF_PERM_ACCESSIBILITY
        data = doc.tobytes(
            encryption=fitz.PDF_ENCRYPT_AES_256,
            owner_pw=encrypt_password,
            user_pw=encrypt_password,
            permissions=perm,
        )
    else:
        data = doc.tobytes()
    doc.close()
    return data


def make_unique_pdf(tag: str | None = None) -> bytes:
    """Generate a valid single-page PDF with unique content to avoid hash collisions."""
    unique = tag or uuid.uuid4().hex
    return make_pdf([f"Unique document content token {unique}."])
