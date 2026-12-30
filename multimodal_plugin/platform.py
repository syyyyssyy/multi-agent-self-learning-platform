"""Validated handoff to independent roles and group-chat adapters."""

from collections.abc import Iterable

from pydantic import AwareDatetime, Field, TypeAdapter

from .schema import Contract, CourseSource, Identifier, NonEmpty

SOURCE = TypeAdapter(CourseSource)


class EvidenceReview(Contract):
    review_id: Identifier
    source_id: Identifier
    content_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    segment_id: Identifier
    reviewer: NonEmpty
    reviewed_at: AwareDatetime
    reason: NonEmpty
    corrected_text: NonEmpty | None = None


def prepare_course_evidence(
    sources: Iterable[dict],
    *,
    reviews: Iterable[EvidenceReview | dict] = (),
) -> dict:
    """Keep raw evidence and revisions, and give roles an explicit usable subset."""
    source_metadata = {}
    evidence = {}
    course_id = None
    for payload in sources:
        source = SOURCE.validate_python(payload)
        if course_id is None:
            course_id = source.course_id
        if source.course_id != course_id or source.source_id in source_metadata:
            raise ValueError("Use distinct source IDs from one course.")
        if not source.segments:
            raise ValueError(f"Source {source.source_id} has no citable evidence.")
        source_metadata[source.source_id] = source.model_dump(
            mode="json",
            exclude_none=True,
            exclude={"segments"},
        )
        for segment in source.segments:
            record = segment.model_dump(mode="json", exclude_none=True)
            # Legacy ASR has no review marker and is also unverified.
            record.update(
                source_id=source.source_id,
                review_status="native"
                if segment.method in {"slide_text", "pdf_text"}
                else "needs_review",
                reviews=[],
            )
            evidence[source.source_id, segment.segment_id] = record
    if course_id is None:
        raise ValueError("Supply at least one parsed source.")

    seen_reviews = set()
    review_times = {}
    for item in reviews:
        review = EvidenceReview.model_validate(item)
        key = (review.source_id, review.segment_id)
        record = evidence.get(key)
        if (
            record is None
            or source_metadata[review.source_id]["content_sha256"]
            != review.content_sha256
        ):
            raise ValueError("Review refers to missing or changed evidence.")
        if review.review_id in seen_reviews or (
            key in review_times and review.reviewed_at <= review_times[key]
        ):
            raise ValueError(
                "Review IDs must be unique and ordered by time within each segment."
            )
        seen_reviews.add(review.review_id)
        review_times[key] = review.reviewed_at
        record["reviews"].append(review.model_dump(mode="json", exclude_none=True))
        record["review_status"] = "reviewed"
        record["reviewed_text"] = review.corrected_text or record.get(
            "reviewed_text", record["text"]
        )

    return {
        "course_id": course_id,
        "sources": list(source_metadata.values()),
        "usable_evidence": [
            record
            for record in evidence.values()
            if record["review_status"] != "needs_review"
        ],
        "pending_review": [
            record
            for record in evidence.values()
            if record["review_status"] == "needs_review"
        ],
    }
