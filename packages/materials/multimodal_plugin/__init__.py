"""Reusable local course material parser."""

from .parser import MultimodalParser, NoEvidenceError
from .platform import EvidenceReview, prepare_course_evidence
from .schema import CourseSource
from .semantic import SmolVLMAnalyzer
from .vision import ImageContext, Recognition, VisionAnalyzer

from .zhipu import GLMFlashAnalyzer

__all__ = [
    "CourseSource",
    "EvidenceReview",
    "GLMFlashAnalyzer",
    "ImageContext",
    "MultimodalParser",
    "NoEvidenceError",
    "Recognition",
    "SmolVLMAnalyzer",
    "VisionAnalyzer",
    "prepare_course_evidence",
]
