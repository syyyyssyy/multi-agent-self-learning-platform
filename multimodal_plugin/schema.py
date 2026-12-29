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


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Segment(Contract):
    segment_id: Identifier
    text: NonEmpty


class SpeechSegment(Segment):
    method: Literal["asr"] = "asr"
    start_s: Second
    end_s: Second

    @model_validator(mode="after")
    def validate_interval(self):
        if self.end_s <= self.start_s:
            raise ValueError("end_s must be greater than start_s")
        return self


class SlideSegment(Segment):
    method: Literal["slide_text"] = "slide_text"
    page: Page
    section: Literal["title", "body", "table", "notes"]


class Source(Contract):
    schema_version: Literal["1.0"] = "1.0"
    course_id: Identifier
    source_id: Identifier
    filename: NonEmpty
    content_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class VideoSource(Source):
    kind: Literal["video"] = "video"
    duration_s: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    language: Literal["zh"] = "zh"
    model: NonEmpty
    segments: tuple[SpeechSegment, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_segments(self):
        ensure_unique(self.segments)
        previous_start = 0.0
        for item in self.segments:
            if item.start_s < previous_start or item.end_s > self.duration_s:
                raise ValueError(
                    "video segments must be ordered and lie within duration_s"
                )
            previous_start = item.start_s
        return self


class SlidesSource(Source):
    kind: Literal["pptx"] = "pptx"
    total_pages: Page
    segments: tuple[SlideSegment, ...]

    @model_validator(mode="after")
    def validate_pages(self):
        ensure_unique(self.segments)
        if any(item.page > self.total_pages for item in self.segments):
            raise ValueError("slide segment refers to a nonexistent page")
        return self


def ensure_unique(segments: Iterable[Segment]):
    ids = [item.segment_id for item in segments]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate segment_id within source")


CourseSource = Annotated[VideoSource | SlidesSource, Field(discriminator="kind")]
