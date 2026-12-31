"""Persist citable image assets and separate OCR from semantic descriptions."""

import logging
from time import perf_counter
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from os import replace
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from typing import Callable, Literal

from .schema import Confidence, Contract, NonEmpty, ParseIssue

IMAGE_FORMATS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")
PIL_FORMATS = ("PNG", "JPEG", "WEBP", "BMP", "TIFF")
OCR_LOCK = Lock()


class Recognition(Contract):
    text: NonEmpty
    confidence: Confidence | None = None
    model: NonEmpty | None = None


@dataclass(frozen=True)
class ImageContext:
    course_id: str
    source_id: str
    scope: Literal["image", "embedded", "page", "frame"]
    page: int | None = None
    at_s: float | None = None


VisionAnalyzer = Callable[[bytes, ImageContext], Recognition | None]


class VisualAnalysisError(RuntimeError):
    """A machine-readable provider failure to include in the parse result."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@lru_cache(maxsize=1)
def load_ocr():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)


def recognize_text(png: bytes) -> tuple[Recognition, ...]:
    with OCR_LOCK:
        rows, _ = load_ocr()(png)
    return tuple(
        Recognition(text=text, confidence=score)
        for _, text, score in rows or ()
        if text.strip()
    )


def png_bytes(image) -> bytes:
    from PIL import Image, ImageOps

    image = ImageOps.exif_transpose(image)
    image.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
    if "A" in image.getbands() or "transparency" in image.info:
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, "white")
        background.paste(rgba, mask=rgba.getchannel("A"))
        image = background
    else:
        image = image.convert("RGB")
    image.info.clear()
    encoded = BytesIO()
    image.save(encoded, format="PNG")
    return encoded.getvalue()


def decode_image(data: bytes) -> bytes:
    from PIL import Image

    try:
        with Image.open(BytesIO(data), formats=PIL_FORMATS) as image:
            if (
                image.width * image.height > 36_000_000
                or getattr(image, "n_frames", 1) != 1
            ):
                raise ValueError("Image must have one frame and at most 36 megapixels.")
            return png_bytes(image)
    except Image.DecompressionBombError as exc:
        raise ValueError("Image exceeds the supported pixel limit.") from exc


class VisualEvidence:
    def __init__(self, root: Path, analyzer: VisionAnalyzer | None):
        try:
            import PIL  # noqa: F401
        except ImportError as exc:
            raise RuntimeError("Install the [vision] extra to analyze images.") from exc
        self.root = root
        self.analyzer = analyzer
        self.issues: list[ParseIssue] = []

    def analyze(self, png: bytes, context: ImageContext):
        image_path = f"images/{sha256(png).hexdigest()}.png"
        target = self.root / image_path
        target.parent.mkdir(parents=True, exist_ok=True)
        # Publish complete bytes even when multiple jobs produce the same image.
        with NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
            staging = Path(tmp.name)
            try:
                tmp.write(png)
                tmp.close()
                replace(staging, target)
            finally:
                staging.unlink(missing_ok=True)

        found = []
        location = dict(page=context.page, at_s=context.at_s, image_path=image_path)
        started = perf_counter()
        try:
            rows = recognize_text(png)
        except Exception:
            self.issues.append(ParseIssue(code="ocr_failed", **location))
        else:
            if not rows:
                self.issues.append(ParseIssue(code="ocr_no_text", **location))
            found.extend(("ocr", row) for row in rows)
        after_ocr = perf_counter()
        attempted = self.analyzer is not None
        if attempted:
            try:
                description = self.analyzer(png, context)
                if description is not None and not isinstance(description, Recognition):
                    raise TypeError(
                        "Expected Recognition or None from the visual analyzer."
                    )
            except VisualAnalysisError as exc:
                self.issues.append(ParseIssue(code=exc.code, **location))
                # A rejected key or exhausted quota affects the entire document.
                if exc.code in ("visual_auth_failed", "visual_rate_limited"):
                    self.analyzer = None
            except Exception:
                self.issues.append(ParseIssue(code="visual_failed", **location))
            else:
                if description is None:
                    self.issues.append(
                        ParseIssue(code="visual_no_description", **location)
                    )
                else:
                    found.append(("visual", description))
        logging.getLogger("materials.vision").info(
            "image scope=%s page=%s ocr_ms=%d semantic=%s semantic_ms=%d",
            context.scope, context.page, (after_ocr-started)*1000, attempted,
            (perf_counter()-after_ocr)*1000)
        return image_path, found
