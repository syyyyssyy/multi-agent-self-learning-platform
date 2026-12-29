"""Extract native PowerPoint text, retaining original page and section."""

from pathlib import Path

from .schema import SlideSegment


def iter_shape_text(shapes, title_id):
    for shape in shapes:
        if shape.has_table:
            for row in shape.table.rows:
                cells = [cell.text.strip() for cell in row.cells if not cell.is_spanned]
                if any(cells):
                    yield "table", " | ".join(cells)
        elif shape.has_text_frame:
            yield "title" if shape.shape_id == title_id else "body", shape.text
        elif hasattr(shape, "shapes"):
            yield from iter_shape_text(shape.shapes, title_id)


def extract_slides(path: Path) -> tuple[int, tuple[SlideSegment, ...]]:
    try:
        from pptx import Presentation
    except ImportError as exc:
        raise RuntimeError(
            "Install the [slides] extra to read PowerPoint files."
        ) from exc

    presentation = Presentation(str(path))
    segments = []
    for page, slide in enumerate(presentation.slides, 1):
        title = slide.shapes.title
        blocks = list(
            iter_shape_text(slide.shapes, title.shape_id if title is not None else None)
        )
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame
            if notes is not None:
                blocks.append(("notes", notes.text))
        for index, (section, text) in enumerate(blocks, 1):
            if text.strip():
                segments.append(
                    SlideSegment(
                        segment_id=f"p{page:04d}-b{index:03d}",
                        page=page,
                        section=section,
                        text=text,
                    )
                )
    return len(presentation.slides), tuple(segments)
