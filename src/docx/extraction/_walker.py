"""Single internal traversal producing structured content under a revision view.

Iterates direct children only (no per-run XPath). The field state machine runs
on the raw element stream regardless of the view, so revision filtering never
leaks field code into subsequent content. This module is private; the revision
API of a later release reuses the same container/revision/field decisions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, cast

from docx.extraction.content import (
    Block,
    CellContent,
    DocumentContent,
    ParagraphContent,
    RevisionView,
    RowContent,
    TableContent,
)
from docx.inspection import Finding
from docx.oxml import revision as rev
from docx.oxml.ns import qn

if TYPE_CHECKING:
    from lxml.etree import _Element as etree_Element  # pyright: ignore[reportPrivateUsage]

    from docx.oxml.document import CT_Document
    from docx.oxml.table import CT_Row, CT_Tc

_W_P = qn("w:p")
_W_R = qn("w:r")
_W_TBL = qn("w:tbl")
_W_TR = qn("w:tr")
_W_TC = qn("w:tc")
_W_SDT = qn("w:sdt")
_W_SDTCNTNT = qn("w:sdtContent")
_W_CUSTOMXML = qn("w:customXml")
_W_HYPERLINK = qn("w:hyperlink")
_W_SMARTTAG = qn("w:smartTag")
_W_DIR = qn("w:dir")
_W_BDO = qn("w:bdo")
_W_FLDSIMPLE = qn("w:fldSimple")
_W_FLDCHAR = qn("w:fldChar")
_W_INSTRTEXT = qn("w:instrText")
_W_DELINSTRTEXT = qn("w:delInstrText")
_W_T = qn("w:t")
_W_DELTEXT = qn("w:delText")
_W_TYPE = qn("w:fldCharType")
_W_ALTCHUNK = qn("w:altChunk")
_W_PPR = qn("w:pPr")
_W_SECTPR = qn("w:sectPr")
_W_TBLGRID = qn("w:tblGrid")
_W_GRIDCOL = qn("w:gridCol")
_W_TXBXCONTENT = qn("w:txbxContent")
_MC_ALTERNATECONTENT = qn("mc:AlternateContent")
_W_RUBY = qn("w:ruby")
_W_RUBYBASE = qn("w:rubyBase")
_M_T = qn("m:t")
_MATH_TAGS = frozenset((qn("m:oMath"), qn("m:oMathPara")))

# -- run inner-content elements with a registered __str__() translation --
_CHAR_TAGS = frozenset(qn(tag) for tag in ("w:tab", "w:ptab", "w:cr", "w:br", "w:noBreakHyphen"))
_IGNORED_CHAR_TAGS = frozenset(qn(tag) for tag in ("w:softHyphen", "w:sym"))

# -- graphics that may host text boxes; never extracted, reported when non-empty --
_GRAPHICS_TAGS = frozenset((qn("w:drawing"), qn("w:pict"), qn("w:object"), _MC_ALTERNATECONTENT))

# -- transparent containers whose content stays at its original position --
_BLOCK_CONTAINERS = (
    frozenset((_W_SDT, _W_CUSTOMXML, _W_SMARTTAG, _W_DIR, _W_BDO)) | rev.CONTENT_REVISION_TAGS
)
_INLINE_CONTAINERS = frozenset(
    (_W_HYPERLINK, _W_SMARTTAG, _W_DIR, _W_BDO, _W_CUSTOMXML, _W_FLDSIMPLE)
)

# -- elements that produce no block and never break a paragraph-merge chain --
_NON_BLOCK_TAGS = (
    frozenset(
        qn(tag)
        for tag in (
            "w:bookmarkStart",
            "w:bookmarkEnd",
            "w:commentRangeStart",
            "w:commentRangeEnd",
            "w:permStart",
            "w:permEnd",
            "w:proofErr",
        )
    )
    | rev.RANGE_MARKER_TAGS
)
_SKIPPABLE_BLOCK_TAGS = _NON_BLOCK_TAGS | {_W_SECTPR}

# -- run children that carry no text --
_RUN_SILENT_TAGS = frozenset(
    qn(tag)
    for tag in (
        "w:rPr",
        "w:commentReference",
        "w:footnoteReference",
        "w:endnoteReference",
        "w:annotationRef",
        "w:lastRenderedPageBreak",
        "w:separator",
        "w:continuationSeparator",
        "w:pgNum",
        "w:dayShort",
        "w:dayLong",
        "w:monthShort",
        "w:monthLong",
        "w:yearShort",
        "w:yearLong",
    )
)


@dataclass
class _Chain:
    """One vertical-merge chain tracked over raw rows (including filtered ones)."""

    span: int
    origin: CellContent | None
    last_row: int


@dataclass
class _RawCell:
    offset: int
    span: int
    vmerge: str | None
    blocks: list[Block]
    alive: bool


@dataclass
class _RawRow:
    alive: bool
    grid_before: int
    grid_after: int
    cells: list[_RawCell]


class _Walker:
    """Stateful single-pass walker over one story (main document body)."""

    def __init__(self, view: RevisionView, partname: str) -> None:
        self._view = view
        self._partname = partname
        self._findings: list[Finding] = []
        # -- one in-result flag per open complex field, innermost last --
        self._fields: list[bool] = []

    @property
    def findings(self) -> tuple[Finding, ...]:
        return tuple(self._findings)

    def finish(self) -> None:
        """Report fields left open at the end of the story."""
        for _ in self._fields:
            self._finding("unbalanced_field", "field not closed before end of story")
        self._fields.clear()

    # -- blocks ---------------------------------------------------------------

    def walk_blocks(self, parent: etree_Element, alive: bool) -> list[Block]:
        """Walk block-level children, applying paragraph-mark merge chains."""
        blocks: list[Block] = []
        pending: list[str] | None = None
        for child in parent:
            tag = child.tag
            if tag == _W_P:
                text = self._paragraph_text(child, alive)
                if not alive:
                    continue
                if self._mark_survives(child):
                    if pending is not None:
                        blocks.append(ParagraphContent("".join(pending) + text))
                        pending = None
                    else:
                        blocks.append(ParagraphContent(text))
                else:
                    if pending is None:
                        pending = []
                    pending.append(text)
            elif tag == _W_TBL:
                table = self._walk_table(child, alive)
                if alive:
                    if pending is not None:
                        self._flush_pending(
                            blocks, pending, "paragraph-mark merge cannot cross a table"
                        )
                        pending = None
                    blocks.append(table)
            elif tag in _BLOCK_CONTAINERS:
                sub_alive = alive and self._revision_survives(child)
                content = child.find(_W_SDTCNTNT) if tag == _W_SDT else child
                sub = self.walk_blocks(content, sub_alive) if content is not None else []
                if not sub:
                    continue
                if pending is not None:
                    self._flush_pending(
                        blocks, pending, "paragraph-mark merge crosses a container boundary"
                    )
                    pending = None
                blocks.extend(sub)
            elif tag in _SKIPPABLE_BLOCK_TAGS:
                continue
            elif tag == _W_ALTCHUNK:
                if alive:
                    self._finding("skipped_content", "w:altChunk content is not extracted")
            elif tag in _GRAPHICS_TAGS:
                self._check_graphics(child, alive)
            elif tag in _MATH_TAGS:
                self._check_math(child, alive)
            elif alive and _has_text(child):
                self._finding(
                    "skipped_content", f"unrecognized element <{tag}> with text is not extracted"
                )
        if pending is not None:
            self._flush_pending(blocks, pending, "paragraph-mark merge at end of container")
        return blocks

    def _flush_pending(self, blocks: list[Block], pending: list[str], reason: str) -> None:
        blocks.append(ParagraphContent("".join(pending)))
        self._finding("unsupported_revision_structure", reason)

    # -- inline ---------------------------------------------------------------

    def _paragraph_text(self, p: etree_Element, alive: bool) -> str:
        parts: list[str] = []
        self._walk_inline(p, alive, parts)
        return "".join(parts)

    def _walk_inline(self, parent: etree_Element, alive: bool, parts: list[str]) -> None:
        for child in parent:
            tag = child.tag
            if tag == _W_R:
                self._walk_run(child, alive, parts)
            elif tag == _W_SDT:
                content = child.find(_W_SDTCNTNT)
                if content is not None:
                    self._walk_inline(content, alive, parts)
            elif tag == _W_RUBY:
                # -- base text is content; the phonetic annotation (w:rt) is not --
                base = child.find(_W_RUBYBASE)
                if base is not None:
                    self._walk_inline(base, alive, parts)
            elif tag in _INLINE_CONTAINERS:
                self._walk_inline(child, alive, parts)
            elif tag in rev.CONTENT_REVISION_TAGS:
                self._walk_inline(child, alive and self._revision_survives(child), parts)
            elif tag in _GRAPHICS_TAGS:
                self._check_graphics(child, alive)
            elif tag == _W_ALTCHUNK:
                if alive:
                    self._finding("skipped_content", "w:altChunk content is not extracted")
            elif tag in _NON_BLOCK_TAGS or tag == _W_PPR:
                continue
            elif tag in _MATH_TAGS:
                self._check_math(child, alive)
            elif alive and _has_text(child):
                self._finding(
                    "skipped_content", f"unrecognized element <{tag}> with text is not extracted"
                )

    def _walk_run(self, r: etree_Element, alive: bool, parts: list[str]) -> None:
        for child in r:
            tag = child.tag
            if tag == _W_FLDCHAR:
                self._field_char(child)
            elif tag in (_W_INSTRTEXT, _W_DELINSTRTEXT):
                continue
            elif tag in (_W_T, _W_DELTEXT):
                if self._emits(alive):
                    parts.append(child.text or "")
            elif tag in _CHAR_TAGS:
                if self._emits(alive):
                    parts.append(str(child))
            elif tag in _IGNORED_CHAR_TAGS:
                continue
            elif tag in _GRAPHICS_TAGS:
                self._check_graphics(child, alive)
            elif tag in _RUN_SILENT_TAGS:
                continue
            elif alive and _has_text(child):
                self._finding(
                    "skipped_content", f"unrecognized element <{tag}> with text is not extracted"
                )

    # -- fields ---------------------------------------------------------------

    def _emits(self, alive: bool) -> bool:
        # -- text emits only when every open field is in its result region --
        return alive and all(self._fields)

    def _field_char(self, e: etree_Element) -> None:
        kind = e.get(_W_TYPE)
        if kind == "begin":
            self._fields.append(False)
        elif kind == "separate":
            if not self._fields:
                self._finding("unbalanced_field", "field separate without matching begin")
            else:
                self._fields[-1] = True
        elif kind == "end":
            if not self._fields:
                self._finding("unbalanced_field", "field end without matching begin")
            else:
                self._fields.pop()
        else:
            self._finding("unbalanced_field", "fldChar without a valid fldCharType is ignored")

    # -- tables ---------------------------------------------------------------

    def _walk_table(self, tbl: etree_Element, alive: bool) -> TableContent:
        raw_rows: list[_RawRow] = []
        self._collect_rows(tbl, alive, raw_rows)

        chains: dict[int, _Chain] = {}
        rows: list[RowContent] = []
        row_widths: list[int] = []
        for row_idx, raw in enumerate(raw_rows):
            out_cells: list[CellContent] = []
            for rc in raw.cells:
                chain = chains.get(rc.offset)
                attached = (
                    rc.vmerge == "continue"
                    and chain is not None
                    and chain.span == rc.span
                    and chain.last_row == row_idx - 1
                )
                vm: Literal["restart", "continue"] | None
                if rc.vmerge == "continue":
                    if attached:
                        assert chain is not None
                        vm = "continue" if chain.origin is not None else "restart"
                    else:
                        vm = "restart"
                        if rc.alive:
                            self._finding(
                                "orphan_vertical_merge",
                                "vMerge continue without a matching origin in the previous row",
                            )
                elif rc.vmerge == "restart":
                    vm = "restart"
                else:
                    vm = None

                cell: CellContent | None = None
                if rc.alive:
                    cell = CellContent(tuple(rc.blocks), rc.span, vm)
                    out_cells.append(cell)
                    if (
                        rc.vmerge == "continue"
                        and vm == "continue"
                        and _cell_has_content(rc.blocks)
                    ):
                        self._finding(
                            "merged_cell_content_hidden",
                            "vertically merged continuation cell carries its own content",
                        )

                # -- chain bookkeeping runs on raw rows, filtered ones included --
                if vm == "restart":
                    chains[rc.offset] = _Chain(rc.span, cell, row_idx)
                elif attached:
                    assert chain is not None
                    chain.last_row = row_idx
                else:
                    for start in list(chains):
                        if rc.offset <= start < rc.offset + rc.span:
                            del chains[start]
            for start in list(chains):
                if chains[start].last_row != row_idx:
                    del chains[start]
            if raw.alive:
                rows.append(RowContent(tuple(out_cells), raw.grid_before, raw.grid_after))
                row_widths.append(
                    raw.grid_before + sum(rc.span for rc in raw.cells if rc.alive) + raw.grid_after
                )

        grid_elm = tbl.find(_W_TBLGRID)
        grid_cols = len(grid_elm.findall(_W_GRIDCOL)) if grid_elm is not None else None
        max_width = max(row_widths, default=0)
        if grid_cols is None or max_width > grid_cols:
            column_count = max_width
            if alive:
                self._finding(
                    "table_grid_mismatch",
                    "table rows do not agree with w:tblGrid; column count taken from rows",
                )
        else:
            column_count = grid_cols
        return TableContent(tuple(rows), column_count)

    def _collect_rows(self, parent: etree_Element, alive: bool, rows: list[_RawRow]) -> None:
        for child in parent:
            tag = child.tag
            if tag == _W_TR:
                rows.append(self._raw_row(child, alive and self._row_survives(child)))
            elif tag in rev.CONTENT_REVISION_TAGS:
                self._collect_rows(child, alive and self._revision_survives(child), rows)
            elif tag == _W_SDT:
                content = child.find(_W_SDTCNTNT)
                if content is not None:
                    self._collect_rows(content, alive, rows)
            elif tag == _W_CUSTOMXML:
                self._collect_rows(child, alive, rows)

    def _raw_row(self, tr: etree_Element, alive: bool) -> _RawRow:
        row = cast("CT_Row", tr)
        cells: list[_RawCell] = []
        offset = row.grid_before
        for tc, cell_alive in self._iter_cells(tr, alive):
            cell = cast("CT_Tc", tc)
            span = cell.grid_span
            tcPr = cell.tcPr
            vmerge = tcPr.vMerge_val if tcPr is not None else None
            blocks = self.walk_blocks(tc, cell_alive)
            if cell_alive and tcPr is not None and rev.has_cell_revision(tcPr):
                self._finding(
                    "unsupported_revision_structure",
                    "cell-level revision (cellIns/cellDel/cellMerge) is not interpreted",
                )
            cells.append(_RawCell(offset, span, vmerge, blocks, cell_alive))
            # -- dead wrapped cells consume no grid columns in a surviving row;
            # -- filtered rows keep their raw layout for chain continuity --
            if cell_alive or not alive:
                offset += span
        return _RawRow(alive, row.grid_before, row.grid_after, cells)

    def _iter_cells(self, parent: etree_Element, alive: bool) -> list[tuple[etree_Element, bool]]:
        cells: list[tuple[etree_Element, bool]] = []
        for child in parent:
            tag = child.tag
            if tag == _W_TC:
                cells.append((child, alive))
            elif tag in rev.CONTENT_REVISION_TAGS:
                cells.extend(self._iter_cells(child, alive and self._revision_survives(child)))
            elif tag == _W_SDT:
                content = child.find(_W_SDTCNTNT)
                if content is not None:
                    cells.extend(self._iter_cells(content, alive))
            elif tag == _W_CUSTOMXML:
                cells.extend(self._iter_cells(child, alive))
        return cells

    # -- revision liveness ------------------------------------------------------

    def _survives(self, effect: rev.RevisionEffect | None) -> bool:
        if effect is None:
            return True
        return (effect == "insert") == (self._view is RevisionView.CURRENT)

    def _revision_survives(self, e: etree_Element) -> bool:
        return self._survives(rev.content_effect(e))

    def _mark_survives(self, p: etree_Element) -> bool:
        return all(self._survives(effect) for effect in rev.paragraph_mark_effects(p))

    def _row_survives(self, tr: etree_Element) -> bool:
        return all(self._survives(effect) for effect in rev.row_effects(tr))

    # -- skipped content --------------------------------------------------------

    def _check_graphics(self, e: etree_Element, alive: bool) -> None:
        if not alive:
            return
        if e.tag == _MC_ALTERNATECONTENT:
            # -- never read Choice and Fallback together; only probe for text --
            texts = e.iter(_W_T, _W_DELTEXT)
        else:
            texts = (t for tx in e.iter(_W_TXBXCONTENT) for t in tx.iter(_W_T, _W_DELTEXT))
        if any((t.text or "").strip() for t in texts):
            self._finding("skipped_content", "text box content is not extracted")

    def _check_math(self, e: etree_Element, alive: bool) -> None:
        if not alive:
            return
        if any((t.text or "").strip() for t in e.iter(_M_T, _W_T, _W_DELTEXT)):
            self._finding("skipped_content", "math content is not extracted")

    def _finding(self, code: str, message: str) -> None:
        self._findings.append(Finding(code=code, partname=self._partname, message=message))


def _has_text(e: etree_Element) -> bool:
    return any((t.text or "").strip() for t in e.iter(_W_T, _W_DELTEXT))


def _cell_has_content(blocks: list[Block]) -> bool:
    return any(b.text if isinstance(b, ParagraphContent) else True for b in blocks)


def extract_document_content(
    document: CT_Document, partname: str, view: RevisionView
) -> DocumentContent:
    """Extract the main document story under `view`; never modifies the document."""
    walker = _Walker(view, partname.lstrip("/"))
    blocks = walker.walk_blocks(document.body, alive=True)
    walker.finish()
    return DocumentContent(tuple(blocks), view, walker.findings)
