"""Read native PDF text and render page images for PDF and slide previews."""

from contextlib import closing, contextmanager
from pathlib import Path
from threading import Lock

from .vision import png_bytes

PDFIUM_LOCK = Lock()


@contextmanager
def open_pdf(path: Path):
    try:
        import pypdfium2
    except ImportError as exc:
        raise RuntimeError(
            "Install the [pdf] or [vision] extra to read PDF files."
        ) from exc
    with PDFIUM_LOCK:
        try:
            document = pypdfium2.PdfDocument(path)
        except pypdfium2.PdfiumError as exc:
            raise ValueError(
                "Cannot open PDF. Check its format and password protection."
            ) from exc
    try:
        yield document
    finally:
        with PDFIUM_LOCK:
            document.close()


def page_count(document) -> int:
    with PDFIUM_LOCK:
        return len(document)


def extract_page_text(document, page: int) -> str:
    from pypdfium2 import PdfiumError

    with PDFIUM_LOCK:
        try:
            with closing(document[page - 1]) as pdf_page:
                with closing(pdf_page.get_textpage()) as text_page:
                    return text_page.get_text_bounded().replace("\r\n", "\n").strip()
        except PdfiumError as exc:
            raise RuntimeError("Could not extract this PDF page's text.") from exc


def render_page(document, page: int) -> bytes:
    from pypdfium2 import PdfiumError

    with PDFIUM_LOCK:
        try:
            with closing(document[page - 1]) as pdf_page:
                width, height = pdf_page.get_size()
                if min(width, height) <= 0:
                    raise ValueError("Invalid PDF page size.")
                with closing(
                    pdf_page.render(scale=1600 / max(width, height))
                ) as bitmap:
                    return png_bytes(bitmap.to_pil())
        except (PdfiumError, ValueError) as exc:
            raise RuntimeError("Could not render this PDF page.") from exc
