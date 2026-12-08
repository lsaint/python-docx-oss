"""Snapshot contracts: read-only extraction, frozen values, repeatability."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from io import BytesIO
from pathlib import Path

import pytest
from lxml import etree

from docx import Document, RevisionView
from docx.extraction import ParagraphContent, TextFormat

from .helpers import document_bytes, ins, open_body, para, run, tbl, tc, tr


class DescribeSnapshot:
    def it_never_modifies_the_document_xml(self):
        body = ins(para(run("added"))) + para(run("base")) + tbl(tr(tc(para(run("c")))), cols=1)
        doc = open_body(body)
        before = etree.tostring(doc.element)
        doc.extract_content()
        doc.extract_content(view=RevisionView.ORIGINAL)
        assert etree.tostring(doc.element) == before

    def it_returns_equal_results_for_repeated_extraction(self):
        doc = open_body(para(run("a")) + tbl(tr(tc(para(run("b")))), cols=1))
        assert doc.extract_content() == doc.extract_content()

    def it_records_the_view_and_partname(self):
        doc = open_body(para(run("a")))
        content = doc.extract_content(view=RevisionView.ORIGINAL)
        assert content.view is RevisionView.ORIGINAL
        finding_doc = open_body(para(run("a"), '<w:r><w:fldChar w:fldCharType="end"/></w:r>'))
        finding = finding_doc.extract_content().findings[0]
        assert finding.partname == "/word/document.xml"

    def it_freezes_value_objects(self):
        content = open_body(para(run("a"))).extract_content()
        paragraph = content.blocks[0]
        assert isinstance(paragraph, ParagraphContent)
        with pytest.raises(FrozenInstanceError):
            content.blocks = ()  # pyright: ignore[reportAttributeAccessIssue]
        with pytest.raises(FrozenInstanceError):
            paragraph.text = "b"  # pyright: ignore[reportAttributeAccessIssue]
        with pytest.raises(FrozenInstanceError):
            TextFormat().block_separator = "|"  # pyright: ignore[reportAttributeAccessIssue]

    def it_extracts_documents_created_through_the_public_api(self):
        doc = Document()
        doc.add_paragraph("first")
        table = doc.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "a"
        table.cell(0, 1).text = "b"
        table.cell(1, 0).text = "c"
        table.cell(1, 1).text = "d"
        doc.add_paragraph("last")
        content = doc.extract_content()
        assert content.to_text() == "first\na\tb\nc\td\nlast"
        assert content.findings == ()

    def it_loads_from_bytes_and_path_sources(self, tmp_path: Path):
        data = document_bytes(para(run("x")))
        path = tmp_path / "sample.docx"
        path.write_bytes(data)
        assert Document(BytesIO(data)).extract_content().to_text() == "x"
        assert Document(str(path)).extract_content().to_text() == "x"
