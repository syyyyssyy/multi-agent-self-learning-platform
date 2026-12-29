"""Python entry point shared by CLI and platform adapters."""

from hashlib import file_digest
from pathlib import Path

from pydantic import TypeAdapter

from .schema import Identifier, SlidesSource, VideoSource
from .slides import extract_slides
from .video import transcribe

identifier = TypeAdapter(Identifier)


class MultimodalParser:
    def __init__(self, whisper_model: str = "base"):
        self.whisper_model = whisper_model

    def parse(self, *, course_id: str, source_id: str, path: Path) -> dict:
        course_id = identifier.validate_python(course_id)
        source_id = identifier.validate_python(source_id)
        path = Path(path)
        suffix = path.suffix.lower()
        if suffix not in (".mp4", ".pptx"):
            raise ValueError("Supported formats are .mp4 and .pptx.")
        if not path.is_file():
            raise FileNotFoundError(path)

        with path.open("rb") as source:
            digest = file_digest(source, "sha256").hexdigest()
        fields = dict(
            course_id=course_id,
            source_id=source_id,
            filename=path.name,
            content_sha256=digest,
        )

        if suffix == ".pptx":
            pages, segments = extract_slides(path)
            result = SlidesSource(**fields, total_pages=pages, segments=segments)
        else:
            duration, segments = transcribe(path, self.whisper_model)
            # A local model directory may contain personal machine path components.
            model_label = Path(self.whisper_model).name
            result = VideoSource(
                **fields, duration_s=duration, segments=segments, model=model_label
            )
        return result.model_dump(mode="json")
