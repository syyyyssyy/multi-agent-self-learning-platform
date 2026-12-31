"""Versioned evidence contract for the parser and external consumers."""

from collections.abc import Iterable
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Identifier = Annotated[
    str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")
]
Second = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Page = Annotated[int, Field(ge=1, strict=True)]
Confidence = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
ImagePath = Annotated[str, StringConstraints(pattern=r"^images/[a-f0-9]{64}\.png$")]
ReviewStatus = Literal["needs_review"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Segment(Contract):
    segment_id: Identifier
    text: NonEmpty


class SpeechSegment(Segment):
    method: Literal["asr"] = "asr"
    start_s: Second
    end_s: Second
    confidence: Confidence | None = None
    review_status: ReviewStatus | None = None

    @model_validator(mode="after")
    def validate_interval(self):
        if self.end_s <= self.start_s:
            raise ValueError("end_s must be greater than start_s")
        return self


class SlideSegment(Segment):
    method: Literal["slide_text"] = "slide_text"
    page: Page
    section: Literal["title", "body", "table", "notes"]


class PdfTextSegment(Segment):
    method: Literal["pdf_text"] = "pdf_text"
    page: Page


class ImageSegment(Segment):
    method: Literal["ocr", "visual"]
    image_path: ImagePath
    confidence: Confidence | None = None
    model: NonEmpty | None = None
    review_status: ReviewStatus = "needs_review"


class SlideImageSegment(ImageSegment):
    page: Page


class FrameSegment(ImageSegment):
    start_s: Second
    end_s: Second

    @model_validator(mode="after")
    def validate_point(self):
        if self.start_s != self.end_s:
            raise ValueError("a sampled frame must have a point timestamp")
        return self


class ImageAsset(Contract):
    image_path: ImagePath


class SlideImageAsset(ImageAsset):
    page: Page
    scope: Literal["embedded", "page"]


class FrameAsset(ImageAsset):
    at_s: Second


class ParseIssue(Contract):
    code: Identifier
    page: Page | None = None
    image_path: ImagePath | None = None
    at_s: Second | None = None


class Source(Contract):
    schema_version: Literal["1.0", "1.1"] = "1.0"
    course_id: Identifier
    source_id: Identifier
    filename: NonEmpty
    content_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    issues: tuple[ParseIssue, ...] = ()


class VideoSource(Source):
    kind: Literal["video"] = "video"
    duration_s: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    language: Literal["zh"] = "zh"
    model: NonEmpty
    segments: tuple[
        Annotated[SpeechSegment | FrameSegment, Field(discriminator="method")], ...
    ] = Field(min_length=1)
    images: tuple[FrameAsset, ...] = ()

    @model_validator(mode="after")
    def validate_segments(self):
        ensure_unique(self.segments)
        locations = {(image.image_path, image.at_s) for image in self.images}
        if len(locations) != len(self.images) or any(
            image.at_s > self.duration_s for image in self.images
        ):
            raise ValueError("invalid video image locations")
        previous_start = 0.0
        for item in self.segments:
            if item.start_s < previous_start or item.end_s > self.duration_s:
                raise ValueError(
                    "video segments must be ordered and lie within duration_s"
                )
            if (
                isinstance(item, FrameSegment)
                and (item.image_path, item.start_s) not in locations
            ):
                raise ValueError(
                    "video segment refers to a missing image at its timestamp"
                )
            previous_start = item.start_s
        return self


class PagedSource(Source):
    kind: Literal["ppt", "pptx", "pdf"]
    total_pages: Page
    segments: tuple[SlideSegment | PdfTextSegment | SlideImageSegment, ...]
    images: tuple[SlideImageAsset, ...] = ()

    @model_validator(mode="after")
    def validate_pages(self):
        ensure_unique(self.segments)
        if any(item.page > self.total_pages for item in (*self.segments, *self.images)):
            raise ValueError("page evidence refers to a nonexistent page")
        locations = {(image.image_path, image.page) for image in self.images}
        if any(
            isinstance(item, SlideImageSegment)
            and (item.image_path, item.page) not in locations
            for item in self.segments
        ):
            raise ValueError("page segment refers to a missing image on its page")
        if (self.schema_version == "1.1" or self.kind == "pdf") and not self.segments:
            raise ValueError("no citable page content")
        return self


class SlidesSource(PagedSource):
    kind: Literal["ppt", "pptx"] = "pptx"
    segments: tuple[
        Annotated[SlideSegment | SlideImageSegment, Field(discriminator="method")], ...
    ]


class PdfSource(PagedSource):
    kind: Literal["pdf"] = "pdf"
    segments: tuple[
        Annotated[PdfTextSegment | SlideImageSegment, Field(discriminator="method")],
        ...,
    ]


class StillImageSource(Source):
    kind: Literal["image"] = "image"
    segments: tuple[ImageSegment, ...] = Field(min_length=1)
    images: tuple[ImageAsset, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_images(self):
        ensure_unique(self.segments)
        paths = {image.image_path for image in self.images}
        if any(item.image_path not in paths for item in self.segments):
            raise ValueError("segment refers to a missing image")
        return self


def ensure_unique(segments: Iterable[Segment]):
    ids = [item.segment_id for item in segments]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate segment_id within source")


CourseSource = Annotated[
    VideoSource | SlidesSource | PdfSource | StillImageSource,
    Field(discriminator="kind"),
]
