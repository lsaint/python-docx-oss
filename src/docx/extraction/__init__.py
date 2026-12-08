"""Read-only text and table extraction under a revision view.

Public entry point is :meth:`docx.document.Document.extract_content`; the
structured result is a frozen snapshot that can be serialized with
:meth:`DocumentContent.to_text`.
"""

from docx.extraction.content import (
    CellContent,
    DocumentContent,
    ParagraphContent,
    RevisionView,
    RowContent,
    TableContent,
    TextFormat,
)

__all__ = [
    "CellContent",
    "DocumentContent",
    "ParagraphContent",
    "RevisionView",
    "RowContent",
    "TableContent",
    "TextFormat",
]
