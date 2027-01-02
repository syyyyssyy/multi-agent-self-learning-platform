from pathlib import Path

from contextlib import closing

import pytest

from multimodal_plugin import (
    MultimodalParser,
    NoEvidenceError,
    Recognition,
    prepare_course_evidence,
)


def native_pdf(path: Path):
    # Minimal text-layer PDF using one standard font.
    content = b"BT /F1 20 Tf 30 80 Td (Course notes) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 150] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream",
    ]
    data = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += f"{index} 0 obj\n".encode() + obj + b"\nendobj\n"
    start = len(data)
    data += b"xref\n0 6\n0000000000 65535 f \n"
    for offset in offsets:
        data += f"{offset:010} 00000 n \n".encode()
    data += f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
    path.write_bytes(data)


def test_pdf_native_text_and_scan_with_page_previews(tmp_path, monkeypatch):
    pdfium = pytest.importorskip("pypdfium2")
    image = pytest.importorskip("PIL.Image")
    text_file, scan_file, mixed_file = (
        tmp_path / name for name in ("native.pdf", "scan.pdf", "mixed.pdf")
    )
    native_pdf(text_file)
    image.new("RGB", (300, 150), "white").save(scan_file)
    mixed = pdfium.PdfDocument.new()
    try:
        for path in (text_file, scan_file):
            with closing(pdfium.PdfDocument(path)) as source:
                mixed.import_pages(source)
        mixed.save(mixed_file)
    finally:
        mixed.close()

    ids = {"course_id": "test-course", "source_id": "document"}
    native = MultimodalParser().parse(path=mixed_file, **ids)
    assert native["kind"] == "pdf"
    assert native["total_pages"] == 2
    assert native["segments"][0]["text"] == "Course notes"
    assert native["issues"] == [{"code": "pdf_no_native_text", "page": 2}]
    with pytest.raises(NoEvidenceError, match="scanned PDFs"):
        MultimodalParser().parse(path=scan_file, **ids)

    rows = iter([Recognition(text="Course notes"), Recognition(text="Scanned notes")])
    monkeypatch.setattr(
        "multimodal_plugin.vision.recognize_text", lambda png: (next(rows),)
    )
    asset_dir = tmp_path / "assets"
    result = MultimodalParser(asset_dir=asset_dir).parse(path=mixed_file, **ids)
    assert [(row["method"], row["page"]) for row in result["segments"]] == [
        ("pdf_text", 1),
        ("ocr", 2),
    ]
    assert [asset["page"] for asset in result["images"]] == [1, 2]
    assert all(
        (asset_dir / asset["image_path"]).is_file() for asset in result["images"]
    )
    usable = prepare_course_evidence([result])["usable_evidence"]
    assert [record["text"] for record in usable] == ["Course notes"]


def test_fast_mode_uses_ocr_only_for_sparse_pages(tmp_path, monkeypatch):
    pytest.importorskip("pypdfium2")
    pytest.importorskip("PIL.Image")
    path = tmp_path / "pages.pdf"
    native_pdf(path)
    from multimodal_plugin.workspace import parse_upload
    calls = []
    monkeypatch.setattr("multimodal_plugin.vision.recognize_text",
                        lambda png: calls.append(1) or (Recognition(text="scan"),))
    monkeypatch.setattr("multimodal_plugin.parser.extract_page_text", lambda *args: "文" * 40)
    assert parse_upload(path, tmp_path)["segments"][0]["page"] == 1
    assert not calls
    parse_upload(path, tmp_path, {"fullPdf": True})
    assert len(calls) == 1
    monkeypatch.setattr("multimodal_plugin.parser.extract_page_text", lambda *args: "")
    row = parse_upload(path, tmp_path)["segments"][0]
    assert row["method"] == "ocr"
    assert "review_status" not in row
    assert len(calls) == 2
