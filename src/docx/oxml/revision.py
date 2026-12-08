"""Internal classification of WordprocessingML revision markup.

Single source of truth for revision tag roles, shared by the content-extraction
walker and (in a later release) the revision accept/reject API. Revision elements
remain unregistered bare lxml elements; this module defines tag sets and role
helpers only, never element classes or ``text`` properties.

The same ``w:ins``/``w:del``/``w:moveTo``/``w:moveFrom`` tags serve three roles,
distinguished by their parent:

- content wrappers (inside a paragraph, table, or block container),
- paragraph-mark revisions (inside ``w:pPr/w:rPr``),
- row revisions (inside ``w:trPr``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from docx.oxml.ns import qn

if TYPE_CHECKING:
    from lxml.etree import _Element as etree_Element  # pyright: ignore[reportPrivateUsage]

RevisionEffect = Literal["insert", "delete"]

# -- content-level wrappers; also paragraph-mark and row marks by parent position --
_INSERTION_TAGS = frozenset(qn(tag) for tag in ("w:ins", "w:moveTo"))
_DELETION_TAGS = frozenset(qn(tag) for tag in ("w:del", "w:moveFrom"))

CONTENT_REVISION_TAGS = _INSERTION_TAGS | _DELETION_TAGS

# -- cell-level revisions: kept as-is, reported as unsupported structure --
CELL_REVISION_TAGS = frozenset(qn(tag) for tag in ("w:cellIns", "w:cellDel", "w:cellMerge"))

# -- property-only revisions: never affect extracted text --
PROPERTY_CHANGE_TAGS = frozenset(
    qn(tag)
    for tag in (
        "w:rPrChange",
        "w:pPrChange",
        "w:tblPrChange",
        "w:tblPrExChange",
        "w:trPrChange",
        "w:tcPrChange",
        "w:sectPrChange",
        "w:tblGridChange",
        "w:numberingChange",
    )
)

# -- range markers: carry no content themselves --
RANGE_MARKER_TAGS = frozenset(
    qn(tag)
    for tag in (
        "w:moveFromRangeStart",
        "w:moveFromRangeEnd",
        "w:moveToRangeStart",
        "w:moveToRangeEnd",
        "w:customXmlInsRangeStart",
        "w:customXmlInsRangeEnd",
        "w:customXmlDelRangeStart",
        "w:customXmlDelRangeEnd",
        "w:customXmlMoveFromRangeStart",
        "w:customXmlMoveFromRangeEnd",
        "w:customXmlMoveToRangeStart",
        "w:customXmlMoveToRangeEnd",
    )
)


def content_effect(element: etree_Element) -> RevisionEffect | None:
    """Return "insert"/"delete" for a content revision wrapper, else |None|."""
    tag = element.tag
    if tag in _INSERTION_TAGS:
        return "insert"
    if tag in _DELETION_TAGS:
        return "delete"
    return None


def paragraph_mark_effects(p: etree_Element) -> frozenset[RevisionEffect]:
    """Return all revision effects on the paragraph mark of `p`.

    The mark lives in ``w:pPr/w:rPr`` and may carry several marks at once
    (e.g. inserted by one author, then deleted by another). The mark survives
    a view only when every effect survives it, the same rule as nested
    content wrappers.
    """
    pPr = p.find(qn("w:pPr"))
    if pPr is None:
        return frozenset()
    rPr = pPr.find(qn("w:rPr"))
    if rPr is None:
        return frozenset()
    return frozenset(effect for child in rPr if (effect := content_effect(child)) is not None)


def row_effects(tr: etree_Element) -> frozenset[RevisionEffect]:
    """Return all revision effects on row `tr` (``w:trPr/w:ins|w:del``).

    The row survives a view only when every effect survives it.
    """
    trPr = tr.find(qn("w:trPr"))
    if trPr is None:
        return frozenset()
    return frozenset(effect for child in trPr if (effect := content_effect(child)) is not None)


def has_cell_revision(tcPr: etree_Element) -> bool:
    """True when `tcPr` carries a cell-level revision (cellIns/cellDel/cellMerge)."""
    return any(child.tag in CELL_REVISION_TAGS for child in tcPr)
