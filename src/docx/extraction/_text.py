"""Pure text serialization of structured extraction results."""

from __future__ import annotations

from docx.extraction.content import (
    Block,
    CellContent,
    ParagraphContent,
    TableContent,
    TextFormat,
)


def serialize_blocks(blocks: tuple[Block, ...], format: TextFormat) -> str:
    """Join top-level blocks, optionally dropping empty paragraphs."""
    parts = [
        _block_text(block, format)
        for block in blocks
        if not (
            format.skip_empty_paragraphs and isinstance(block, ParagraphContent) and not block.text
        )
    ]
    return format.block_separator.join(parts)


def _block_text(block: Block, format: TextFormat) -> str:
    if isinstance(block, ParagraphContent):
        return block.text
    return _table_text(block, format)


def _table_text(table: TableContent, format: TextFormat) -> str:
    if format.table_layout == "grid":
        return _grid_text(table, format)
    rows = [
        format.cell_separator.join(_cell_text(cell, format) for cell in row.cells)
        for row in table.rows
    ]
    return format.row_separator.join(rows)


def _grid_text(table: TableContent, format: TextFormat) -> str:
    # -- origin text appears once, at the top-left position of its region --
    seen: set[int] = set()
    rows: list[str] = []
    for line in table.grid():
        texts: list[str] = []
        for cell in line:
            if cell is None or id(cell) in seen:
                texts.append("")
            else:
                seen.add(id(cell))
                texts.append(_cell_text(cell, format))
        rows.append(format.cell_separator.join(texts))
    return format.row_separator.join(rows)


def _cell_text(cell: CellContent, format: TextFormat) -> str:
    parts: list[str] = []
    for block in cell.blocks:
        if isinstance(block, ParagraphContent):
            if format.skip_empty_paragraphs and not block.text:
                continue
            parts.append(block.text)
        else:
            parts.append(_table_text(block, format))
    return format.cell_paragraph_separator.join(parts)
