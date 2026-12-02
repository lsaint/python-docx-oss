"""Explicit package repair and conservative hyperlink normalization."""

from docx.transforms.normalize import normalize
from docx.transforms.repair import RepairPolicy, repair
from docx.transforms.result import (
    Change,
    HyperlinkNormalizationReport,
    HyperlinkTarget,
    TransformationReport,
    TransformationResult,
)

__all__ = [
    "Change",
    "HyperlinkNormalizationReport",
    "HyperlinkTarget",
    "RepairPolicy",
    "TransformationReport",
    "TransformationResult",
    "normalize",
    "repair",
]
