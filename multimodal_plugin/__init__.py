"""Reusable local course material parser."""

from .parser import MultimodalParser, NoEvidenceError
from .platform import EvidenceReview, prepare_course_evidence
from .schema import CourseSource
from .vision import ImageContext, Recognition, VisionAnalyzer

__all__ = [
    "CourseSource",
    "EvidenceReview",
    "ImageContext",
    "MultimodalParser",
    "NoEvidenceError",
    "Recognition",
    "VisionAnalyzer",
    "prepare_course_evidence",
]
