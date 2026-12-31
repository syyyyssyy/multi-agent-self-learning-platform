"""Extract native slide text, embedded picture shapes, and optional page previews."""

from contextlib import contextmanager
from os import getenv
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
from zipfile import is_zipfile

from .pdf import open_pdf, page_count
from .schema import SlideSegment

OLE_SIGNATURE = bytes.fromhex("d0cf11e0a1b11ae1")
PDF_FILTER = (
    'pdf:impress_pdf_Export:{"ExportHiddenSlides":{"type":"boolean","value":"true"}}'
)


def iter_shapes(shapes):
    for shape in shapes:
        yield shape
        if hasattr(shape, "shapes"):
            yield from iter_shapes(shape.shapes)


def iter_shape_text(shapes, title_id):
    for shape in iter_shapes(shapes):
        if shape.has_table:
            for row in shape.table.rows:
                cells = [cell.text.strip() for cell in row.cells if not cell.is_spanned]
                if any(cells):
                    yield "table", " | ".join(cells)
        elif shape.has_text_frame:
            yield "title" if shape.shape_id == title_id else "body", shape.text


def open_slides(path: Path):
    try:
        from pptx import Presentation
        from pptx.exc import PackageNotFoundError
    except ImportError as exc:
        raise RuntimeError(
            "Install the [slides] extra to read PowerPoint files."
        ) from exc
    try:
        presentation = Presentation(str(path))
    except (KeyError, PackageNotFoundError, ValueError) as exc:
        raise ValueError(
            "Cannot read the PPTX package; check its format or export an unencrypted copy."
        ) from exc
    if not presentation.slides:
        raise ValueError("The presentation has no slides.")
    return presentation


def page_text(slide, page: int):
    title = slide.shapes.title
    blocks = list(
        iter_shape_text(slide.shapes, title.shape_id if title is not None else None)
    )
    if slide.has_notes_slide:
        notes = slide.notes_slide.notes_text_frame
        if notes is not None:
            blocks.append(("notes", notes.text))
    return tuple(
        SlideSegment(
            segment_id=f"p{page:04d}-b{index:03d}",
            page=page,
            section=section,
            text=text,
        )
        for index, (section, text) in enumerate(blocks, 1)
        if text.strip()
    )


def picture_shapes(slide):
    from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER

    for shape in iter_shapes(slide.shapes):
        if shape.shape_type == MSO_SHAPE_TYPE.PICTURE or (
            shape.is_placeholder
            and shape.placeholder_format.type == PP_PLACEHOLDER.PICTURE
            and hasattr(shape, "image")
        ):
            yield shape


def find_soffice(configured: Path | None) -> str:
    if configured is not None:
        if not configured.is_file():
            raise RuntimeError("The configured LibreOffice executable does not exist.")
        return str(configured.resolve())
    command = which("soffice.com") or which("soffice") or which("libreoffice")
    if command is not None:
        return command
    for root in (getenv("ProgramFiles"), getenv("ProgramFiles(x86)")):
        if root:
            candidate = Path(root) / "LibreOffice" / "program" / "soffice.com"
            if candidate.is_file():
                return str(candidate)
    raise RuntimeError(
        "Install LibreOffice and supply --soffice, or export the material as .pptx."
    )


def convert_file(
    source: Path, target_dir: Path, filter_name: str, soffice: Path | None
):
    executable = find_soffice(soffice)
    suffix = filter_name.split(":", 1)[0]
    target = target_dir / f"{source.stem}.{suffix}"
    # Rendering needs no extensions. Avoid registering them on every fresh profile.
    extensions = target_dir / "empty-extensions"
    extensions.mkdir(exist_ok=True)
    try:
        result = subprocess.run(
            [
                executable,
                "-env:UserInstallation=" + (target_dir / "profile").resolve().as_uri(),
                "-env:BUNDLED_EXTENSIONS=" + extensions.resolve().as_uri(),
                "--headless",
                "--convert-to",
                filter_name,
                "--outdir",
                str(target_dir.resolve()),
                str(source.resolve()),
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=120,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("LibreOffice conversion timed out.") from exc
    except OSError as exc:
        raise RuntimeError(
            "Cannot start the configured LibreOffice converter."
        ) from exc
    if result.returncode or not target.is_file() or not target.stat().st_size:
        raise ValueError(
            f"LibreOffice could not convert the presentation to {suffix}; check its format or protection."
        )
    return target


@contextmanager
def presentation_file(path: Path, soffice: Path | None):
    if path.suffix.lower() != ".ppt" or is_zipfile(path):
        yield path
        return
    with path.open("rb") as source:
        if source.read(len(OLE_SIGNATURE)) != OLE_SIGNATURE:
            raise ValueError("The file is not a supported PowerPoint presentation.")
    with TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        yield convert_file(
            path, Path(directory), "pptx:Impress Office Open XML", soffice
        )


@contextmanager
def rendered_pages(path: Path, count: int, soffice: Path | None):
    with TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        pdf_path = convert_file(path, Path(directory), PDF_FILTER, soffice)
        with open_pdf(pdf_path) as pdf:
            if page_count(pdf) != count:
                raise ValueError("Rendered page count differs from the slide count.")
            yield pdf
