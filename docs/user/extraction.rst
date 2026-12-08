.. _extraction:

Extracting text and tables
==========================

``Document.extract_content()`` reads the main document story into a frozen,
structured snapshot. It is the authoritative entry point for full-text reads;
unlike ``Paragraph.text``, it also reads text inside revision marks, content
controls, and other transparent containers, and it interprets fields::

    from docx import Document, RevisionView

    document = Document("input.docx")
    content = document.extract_content()
    print(content.to_text())

    original = document.extract_content(view=RevisionView.ORIGINAL)

Extraction never modifies the document. The result holds no live XML or proxy
references, so it can be cached, compared, and serialized safely.

Revision views
--------------

``RevisionView.CURRENT`` (the default) reads the document as if every revision
were accepted; ``RevisionView.ORIGINAL`` reads it as if every revision were
rejected. There is no raw mode interleaving inserted and deleted text.

* Inserted and moved-to content appears only in CURRENT; deleted and moved-from
  content appears only in ORIGINAL.
* A deleted paragraph mark merges the paragraph with the following one in
  CURRENT; an inserted paragraph mark does so in ORIGINAL. Merging stops at
  tables, container ends, and container boundaries, and is reported as
  ``unsupported_revision_structure``.
* Inserted rows appear only in CURRENT; deleted rows only in ORIGINAL.
  Vertical-merge chains are rebuilt over the surviving rows.
* Cell-level revisions (``cellIns``/``cellDel``/``cellMerge``) are not
  interpreted structurally; the cell is kept and each occurrence is reported
  as ``unsupported_revision_structure``.

Structured result
-----------------

``DocumentContent.blocks`` contains ``ParagraphContent`` and ``TableContent``
objects in document order. Tables keep their hierarchy: rows hold physical
cells only, and each cell holds its own blocks (paragraphs and nested tables).
Paragraph text is never trimmed; empty paragraphs keep ``""``.

``TableContent.grid()`` returns a rectangular matrix of
``len(rows) x column_count`` positions. Horizontally merged positions reference
the same ``CellContent`` object; vertically merged positions reference the
chain origin. Unpopulated positions are ``None``. Deduplicate by object
identity (``is``).

Text serialization
------------------

``content.to_text()`` accepts a ``TextFormat``::

    from docx import TextFormat

    text = content.to_text(TextFormat(
        block_separator="\n",
        cell_separator="\t",
        skip_empty_paragraphs=True,
        table_layout="grid",
    ))

In the ``physical`` layout each row outputs its actual cells. In the ``grid``
layout each row outputs ``column_count`` positions; merged-origin text appears
once at its top-left position and covered positions are empty strings, keeping
columns aligned. ``skip_empty_paragraphs`` applies at every level, but cells
and rows always keep their positions. Nested tables are serialized recursively
with the same format. Output is deterministic for the same input and format.

Scope and limitations
---------------------

Supported in the main document story:

* paragraphs and tables, including nested tables;
* transparent containers: block and inline content controls (``w:sdt``),
  ``w:customXml``, ``w:smartTag``, ``w:hyperlink``, ``w:fldSimple``,
  ``w:dir``/``w:bdo``, and ruby base text (``w:ruby``; the phonetic
  annotation is not extracted);
* complex fields: code regions are suppressed, results are output, nesting and
  cross-paragraph fields are supported, and unbalanced fields are reported as
  ``unbalanced_field``.

Not extracted (declared limitations):

* text boxes (including ``mc:AlternateContent`` and VML pictures) and
  ``w:altChunk``; non-empty text boxes are reported as ``skipped_content``;
* math (``m:oMath``/``m:oMathPara``); non-empty math is reported as
  ``skipped_content``;
* headers, footers, footnotes, endnotes, and comments (other stories);
* automatic numbering labels such as "1." (not XML text).

Finding codes
-------------

``content.findings`` reuses ``docx.inspection.Finding``:

* ``skipped_content`` -- text-bearing content outside the extraction scope;
* ``unbalanced_field`` -- a field character without its matching partner;
* ``unsupported_revision_structure`` -- a merge boundary or cell-level revision
  that cannot be interpreted faithfully;
* ``table_grid_mismatch`` -- rows wider than ``w:tblGrid``, or a missing grid;
* ``orphan_vertical_merge`` -- a continuation cell without a matching origin;
* ``merged_cell_content_hidden`` -- a continuation cell carrying its own
  content, which ``grid()`` does not display.
