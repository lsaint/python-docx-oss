"""In-place hyperlink normalization of a loaded ``Document``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from docx.inspection import Finding
from docx.inspection.reader import STORIES, relationship_kind
from docx.opc.part import Part, XmlPart
from docx.transforms.hyperlinks import HyperlinkNormalizer, PartRelationships, Selector
from docx.transforms.result import Change, HyperlinkNormalizationReport

if TYPE_CHECKING:
    from docx.document import Document
    from docx.opc.package import OpcPackage


def _story_parts(document: Document) -> list[XmlPart]:
    """Return reachable Word story parts (body, headers, footers, notes, comments)."""
    package = document.part.package
    assert package is not None
    stories: dict[int, XmlPart] = {}
    visited: set[int] = set()

    def walk(source: OpcPackage | Part) -> None:
        for rel in source.rels.values():
            if rel.is_external:
                continue
            part = rel.target_part
            if relationship_kind(rel.reltype) in STORIES and isinstance(part, XmlPart):
                stories[id(part)] = part
            if id(part) not in visited:
                visited.add(id(part))
                walk(part)

    walk(package)
    return sorted(stories.values(), key=lambda part: str(part.partname))


def normalize_document_hyperlinks(
    document: Document,
    *,
    hyperlink_fields: bool,
    hyperlink_runs: bool,
    select_hyperlink: Selector | None,
) -> HyperlinkNormalizationReport:
    """Apply selected hyperlink normalizations to the loaded document DOM."""
    if not hyperlink_fields and not hyperlink_runs:
        return HyperlinkNormalizationReport()
    changes: list[Change] = []
    skipped: list[Finding] = []
    for part in _story_parts(document):
        normalizer = HyperlinkNormalizer(
            str(part.partname).lstrip("/"),
            PartRelationships(part.rels),
            select_hyperlink,
            changes,
            skipped,
        )
        if hyperlink_fields:
            normalizer.convert_fields(part.element)
        if hyperlink_runs:
            normalizer.merge_runs(part.element)
    return HyperlinkNormalizationReport(tuple(changes), tuple(skipped))
