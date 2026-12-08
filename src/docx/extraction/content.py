"""Frozen value objects describing extracted document content under a revision view.

These objects are snapshots: they hold no lxml elements or proxy references and
never modify the document. They can be cached, compared, and serialized safely.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Literal

from docx.inspection import Finding


class RevisionView(Enum):
    """Which revision state extracted content reflects.

    CURRENT reads the document as if every revision were accepted; ORIGINAL
    reads it as if every revision were rejected. There is no raw mode that
    interleaves inserted and deleted text.
    """

    CURRENT = "current"
    ORIGINAL = "original"


@dataclass(frozen=True)
class ParagraphContent:
    """One output paragraph. Text is never trimmed; empty paragraphs keep ``""``."""

    text: str


@dataclass(frozen=True)
class CellContent:
    """One physical table cell (`w:tc`) surviving the view.

    `vertical_merge` is normalized for the view: a continuation whose origin row
    was filtered out is promoted to ``"restart"``. ``"continue"`` cells carry
    their own (usually empty) content, never a copy of the origin's text.
    """

    blocks: tuple[ParagraphContent | TableContent, ...]
    grid_span: int
    vertical_merge: Literal["restart", "continue"] | None


@dataclass(frozen=True)
class RowContent:
    """One table row surviving the view; `cells` holds physical cells only."""

    cells: tuple[CellContent, ...]
    grid_before: int
    grid_after: int


@dataclass(frozen=True)
class TableContent:
    """One table under the view, with vertical-merge chains already rebuilt."""

    rows: tuple[RowContent, ...]
    column_count: int

    def grid(self) -> tuple[tuple[CellContent | None, ...], ...]:
        """Return a `len(rows)` x `column_count` rectangular matrix.

        Horizontally merged positions all reference the same |CellContent|
        object; vertically merged positions reference the chain origin
        (`restart`) object. `grid_before`/`grid_after` and trailing pad
        positions are |None|. Callers deduplicate by object identity (`is`).
        """
        matrix: list[tuple[CellContent | None, ...]] = []
        origins: dict[int, CellContent] = {}
        for row in self.rows:
            line: list[CellContent | None] = [None] * self.column_count
            offset = row.grid_before
            touched: set[int] = set()
            for cell in row.cells:
                span = cell.grid_span
                if cell.vertical_merge == "continue":
                    obj = origins.get(offset, cell)
                    touched.add(offset)
                else:
                    for start in list(origins):
                        if offset <= start < offset + span:
                            del origins[start]
                    obj = cell
                    if cell.vertical_merge == "restart":
                        origins[offset] = cell
                        touched.add(offset)
                for col in range(offset, min(offset + span, self.column_count)):
                    line[col] = obj
                offset += span
            for start in list(origins):
                if start not in touched:
                    del origins[start]
            matrix.append(tuple(line))
        return tuple(matrix)


@dataclass(frozen=True)
class DocumentContent:
    """Main-document-story blocks in document order, under `view`.

    `findings` reports content the extraction could not represent faithfully
    (skipped text boxes, unbalanced fields, unsupported revision structures,
    table-grid mismatches, and hidden merged-cell content).
    """

    blocks: tuple[ParagraphContent | TableContent, ...]
    view: RevisionView
    findings: tuple[Finding, ...] = ()

    def to_text(self, format: TextFormat | None = None) -> str:
        """Serialize to plain text; deterministic for the same input and format."""
        from docx.extraction._text import serialize_blocks

        return serialize_blocks(self.blocks, format if format is not None else TextFormat())


@dataclass(frozen=True)
class TextFormat:
    """Plain-text serialization options.

    `block_separator` joins top-level blocks only; blocks inside one cell are
    joined by `cell_paragraph_separator`. `skip_empty_paragraphs` applies at
    every level, but cells and rows always keep their positions.
    """

    block_separator: str = "\n"
    skip_empty_paragraphs: bool = False
    cell_separator: str = "\t"
    row_separator: str = "\n"
    cell_paragraph_separator: str = "\n"
    table_layout: Literal["physical", "grid"] = "physical"


# -- re-exported for typing convenience in walker signatures --
Block = ParagraphContent | TableContent

__all__ = [
    "RevisionView",
    "ParagraphContent",
    "CellContent",
    "RowContent",
    "TableContent",
    "DocumentContent",
    "TextFormat",
    "Finding",
]
