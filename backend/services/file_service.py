"""
File preprocessing services for invoices.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageOps


class FileProcessingError(Exception):
    """Raised when file normalization or image conversion fails."""


@contextmanager
def normalize_invoice_file(source: Path) -> Iterator[Path]:
    """Provide the original PDF or an oriented JPEG for the duration of OCR."""
    if source.suffix.lower() == ".pdf":
        yield source
        return

    with TemporaryDirectory(prefix="invoiceflow-") as directory:
        destination = Path(directory) / source.with_suffix(".jpg").name
        try:
            with Image.open(source) as image:
                with ImageOps.exif_transpose(image).convert("RGB") as normalized:
                    normalized.save(destination, format="JPEG", quality=95, optimize=True)
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            raise FileProcessingError(f"Failed to normalize image file: {exc}") from exc
        yield destination
