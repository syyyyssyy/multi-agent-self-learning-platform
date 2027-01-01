"""Python entry point shared by CLI and platform adapters."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from hashlib import file_digest, sha256
from pathlib import Path

from pydantic import TypeAdapter

from .pdf import extract_page_text, open_pdf, page_count, render_page

from .schema import (
    FrameAsset,
    FrameSegment,
    Identifier,
    ImageAsset,
    ImageSegment,
    ParseIssue,
    PdfSource,
    PdfTextSegment,
    SlideImageAsset,
    SlideImageSegment,
    SlidesSource,
    StillImageSource,
    VideoSource,
)
from .slides import (
    open_slides,
    page_text,
    picture_shapes,
    presentation_file,
    rendered_pages,
)
from .video import sample_frames, transcribe
from .vision import (
    IMAGE_FORMATS,
    ImageContext,
    VisionAnalyzer,
    VisualEvidence,
    decode_image,
)

identifier = TypeAdapter(Identifier)


class NoEvidenceError(ValueError):
    def __init__(self, message: str, issues):
        self.issues = tuple(issues)
        codes = ", ".join(dict.fromkeys(issue.code for issue in self.issues))
        super().__init__(f"{message} ({codes})" if codes else message)


class MultimodalParser:
    def __init__(
        self,
        whisper_model: str = "base",
        *,
        asset_dir: Path | None = None,
        visual_analyzer: VisionAnalyzer | None = None,
        soffice: Path | None = None,
        render_slides: bool = False,
        frame_count: int = 6,
        fast_video: bool = False,
        pdf_fast: bool = False,
    ):
        if not 1 <= frame_count <= 24:
            raise ValueError("frame_count must be between 1 and 24.")
        if asset_dir is None and (visual_analyzer is not None or render_slides):
            raise ValueError("Supply asset_dir to enable visual processing.")
        self.whisper_model = whisper_model
        self.asset_dir = Path(asset_dir) if asset_dir is not None else None
        self.visual_analyzer = visual_analyzer
        self.soffice = Path(soffice) if soffice is not None else None
        self.render_slides = render_slides
        self.frame_count = frame_count
        self.fast_video = fast_video
        self.pdf_fast = pdf_fast

    def parse(self, *, course_id: str, source_id: str, path: Path) -> dict:
        course_id = identifier.validate_python(course_id)
        source_id = identifier.validate_python(source_id)
        path = Path(path)
        suffix = path.suffix.lower()
        if suffix not in (".mp4", ".ppt", ".pptx", ".pdf", *IMAGE_FORMATS):
            raise ValueError(
                "Supported formats are MP4, PPT, PPTX, PDF, PNG, JPEG, WebP, BMP and TIFF."
            )
        if not path.is_file():
            raise FileNotFoundError(path)

        with path.open("rb") as source:
            digest = file_digest(source, "sha256").hexdigest()
        fields = dict(
            schema_version="1.1",
            course_id=course_id,
            source_id=source_id,
            filename=path.name,
            content_sha256=digest,
        )
        vision = (
            VisualEvidence(self.asset_dir, self.visual_analyzer)
            if self.asset_dir is not None
            else None
        )
        if suffix in (".ppt", ".pptx"):
            result = self._parse_slides(path, fields, vision)
        elif suffix == ".pdf":
            result = self._parse_pdf(path, fields, vision)
        elif suffix == ".mp4":
            result = self._parse_video(path, fields, vision)
        else:
            if vision is None:
                raise ValueError("Image parsing requires asset_dir (CLI: --vision).")
            context = ImageContext(course_id, source_id, "image")
            image_path, rows = vision.analyze(decode_image(path.read_bytes()), context)
            if not rows:
                raise NoEvidenceError(
                    "No text or visual description could be extracted from the image.",
                    vision.issues,
                )
            result = StillImageSource(
                **fields,
                images=(ImageAsset(image_path=image_path),),
                issues=vision.issues,
                segments=[
                    ImageSegment(
                        segment_id=f"i{index:04d}-{method}",
                        method=method,
                        image_path=image_path,
                        **row.model_dump(),
                    )
                    for index, (method, row) in enumerate(rows, 1)
                ],
            )
        return result.model_dump(mode="json", exclude_none=True)

    def _parse_slides(self, path, fields, vision):
        issues = vision.issues if vision is not None else []
        segments = []
        images = []
        with presentation_file(path, self.soffice) as pptx_path, ExitStack() as stack:
            presentation = open_slides(pptx_path)
            count = len(presentation.slides)
            pdf = None
            if self.render_slides:
                try:
                    pdf = stack.enter_context(
                        rendered_pages(pptx_path, count, self.soffice)
                    )
                except (RuntimeError, ValueError):
                    issues.append(ParseIssue(code="slide_render_failed"))
            for page, slide in enumerate(presentation.slides, 1):
                native = page_text(slide, page)
                pictures = list(picture_shapes(slide))
                segments.extend(native)
                if vision is None:
                    if pictures:
                        issues.append(
                            ParseIssue(code="slide_images_skipped", page=page)
                        )
                    if not native:
                        issues.append(ParseIssue(code="slide_no_text", page=page))
                    continue

                page_png = None
                if pdf is not None:
                    try:
                        page_png = render_page(pdf, page)
                    except RuntimeError:
                        issues.append(
                            ParseIssue(code="slide_page_render_failed", page=page)
                        )
                ocr_rows, assets = self._slide_images(
                    vision, fields, page, pictures, page_png, native
                )
                images.extend(assets)
                segments.extend(ocr_rows)
                if not native and not ocr_rows:
                    issues.append(ParseIssue(code="slide_no_text", page=page))
        if not segments:
            raise NoEvidenceError(
                "No citable text or visual description could be extracted from the presentation.",
                issues,
            )
        return SlidesSource(
            **fields,
            kind=path.suffix.lower()[1:],
            total_pages=count,
            segments=segments,
            images=images,
            issues=issues,
        )

    def _parse_pdf(self, path, fields, vision):
        issues = vision.issues if vision is not None else []
        segments = []
        images = []
        from time import perf_counter
        import logging
        log = logging.getLogger("materials.pdf")
        with open_pdf(path) as document:
            count = page_count(document)
            for page in range(1, count + 1):
                started = perf_counter()
                page_text_segments = []
                try:
                    text = extract_page_text(document, page)
                except RuntimeError:
                    issues.append(ParseIssue(code="pdf_text_failed", page=page))
                else:
                    if text:
                        page_text_segments.append(
                            PdfTextSegment(
                                segment_id=f"p{page:04d}-text", page=page, text=text
                            )
                        )
                extracted = perf_counter()
                native_chars = sum(len("".join(row.text.split())) for row in page_text_segments)
                inspect_image = vision is not None and not (self.pdf_fast and native_chars >= 40)
                if inspect_image:
                    try:
                        png = render_page(document, page)
                    except RuntimeError:
                        issues.append(ParseIssue(code="pdf_render_failed", page=page))
                    else:
                        recognized, assets = self._slide_images(
                            vision, fields, page, (), png, page_text_segments
                        )
                        page_text_segments.extend(recognized)
                        images.extend(assets)
                log.info("pdf page=%d/%d chars=%d visual=%s text_ms=%d image_ms=%d",
                         page, count, native_chars, inspect_image, (extracted-started)*1000,
                         (perf_counter()-extracted)*1000)
                if not page_text_segments:
                    issues.append(
                        ParseIssue(
                            code="pdf_no_text"
                            if vision is not None
                            else "pdf_no_native_text",
                            page=page,
                        )
                    )
                segments.extend(page_text_segments)
        if not segments:
            raise NoEvidenceError(
                "No citable PDF content. Enable visual processing for scanned PDFs.",
                issues,
            )
        return PdfSource(
            **fields,
            total_pages=count,
            segments=segments,
            images=images,
            issues=issues,
        )

    @staticmethod
    def _slide_images(vision, fields, page, pictures, page_png, native):
        assets = []
        segments = []
        samples = []
        if page_png is not None:
            samples.append(("page", page_png))
        else:
            for picture in pictures:
                try:
                    samples.append(("embedded", decode_image(picture.image.blob)))
                except (OSError, ValueError, KeyError, AttributeError):
                    vision.issues.append(
                        ParseIssue(code="slide_image_unreadable", page=page)
                    )

        seen = set()
        native_lines = {
            "".join(line.split())
            for item in native
            if getattr(item, "section", None) != "notes"
            for line in item.text.splitlines()
        }
        for index, (scope, png) in enumerate(samples, 1):
            # The same embedded image can occur in multiple shapes on a page.
            digest = sha256(png).digest()
            if digest in seen:
                continue
            seen.add(digest)
            context = ImageContext(
                fields["course_id"], fields["source_id"], scope, page=page
            )
            image_path, rows = vision.analyze(png, context)
            assets.append(
                SlideImageAsset(image_path=image_path, page=page, scope=scope)
            )
            for row_index, (method, row) in enumerate(rows, 1):
                if (
                    scope == "page"
                    and method == "ocr"
                    and "".join(row.text.split()) in native_lines
                ):
                    continue
                segments.append(
                    SlideImageSegment(
                        segment_id=f"p{page:04d}-i{index:03d}-{method}-{row_index:03d}",
                        method=method,
                        page=page,
                        image_path=image_path,
                        **row.model_dump(),
                    )
                )
        return segments, assets

    def _parse_video(self, path, fields, vision):
        issues = vision.issues if vision is not None else []
        images = []
        segments = []
        duration = None
        with ExitStack() as stack:
            pending = None
            if self.fast_video and vision is not None:
                worker = stack.enter_context(ThreadPoolExecutor(max_workers=1))
                pending = worker.submit(transcribe, path, self.whisper_model)
            if vision is not None:
                duration, visual, images = self._video_frames(path, fields, vision)
                segments.extend(visual)
            try:
                audio_duration, speech = (
                    pending.result() if pending is not None
                    else transcribe(path, self.whisper_model)
                )
                duration = audio_duration
                # Preserve ASR priority if an image and speech share a timestamp.
                segments = [*speech, *segments]
            except Exception:
                if vision is None:
                    raise
                issues.append(ParseIssue(code="asr_unavailable"))

        if not segments:
            raise NoEvidenceError(
                "No citable speech, text or visual description could be extracted from the video.",
                issues,
            )
        segments.sort(key=lambda segment: segment.start_s)
        return VideoSource(
            **fields,
            kind="video",
            language="zh",
            duration_s=duration,
            segments=segments,
            model=Path(self.whisper_model).name,
            images=images,
            issues=issues,
        )

    def _video_frames(self, path, fields, vision):
        images = []
        segments = []
        duration = None
        issues = vision.issues
        with closing(sample_frames(path, self.frame_count)) as frames:
            index = 0
            while True:
                try:
                    frame = next(frames, None)
                except (OSError, ValueError, RuntimeError):
                    issues.append(ParseIssue(code="video_frames_unavailable"))
                    break
                if frame is None:
                    if index == 0:
                        issues.append(ParseIssue(code="video_no_frames"))
                    break
                duration, at_s, png = frame
                index += 1
                context = ImageContext(
                    fields["course_id"], fields["source_id"], "frame", at_s=at_s
                )
                image_path, rows = vision.analyze(png, context)
                images.append(FrameAsset(image_path=image_path, at_s=at_s))
                segments.extend(
                    FrameSegment(
                        segment_id=f"f{index:03d}-{method}-{row_index:03d}",
                        method=method,
                        image_path=image_path,
                        start_s=at_s,
                        end_s=at_s,
                        **row.model_dump(),
                    )
                    for row_index, (method, row) in enumerate(rows, 1)
                )
        return duration, segments, images
