"""``Document.normalize_hyperlinks()`` matches ``normalize()`` without package round trips."""

from __future__ import annotations

import io

import pytest
from lxml import etree

from docx import Document, normalize
from docx.transforms import HyperlinkTarget
from tests.inspection.helpers import CT, RT, R, W, package

from .helpers import complex_field, document_parts, link_runs

RT_HYPERLINK = RT + "hyperlink"


def _canonical(element: etree._Element) -> bytes:  # pyright: ignore[reportPrivateUsage]
    return etree.tostring(element, method="c14n")


def _relationships(document: Document) -> list[tuple[str, str]]:
    return sorted(
        (rel.reltype.rsplit("/", 1)[-1], rel.target_ref if rel.is_external else "")
        for rel in document.part.rels.values()
    )


def _compare(parts: dict[str, bytes], **options: object) -> Document:
    content = package(parts)
    expected = normalize(content, **options)  # pyright: ignore[reportArgumentType]
    reference = Document(io.BytesIO(expected.content))
    document = Document(io.BytesIO(content))
    report = document.normalize_hyperlinks(**options)  # pyright: ignore[reportArgumentType]
    assert _canonical(document.element) == _canonical(reference.element)
    assert _relationships(document) == _relationships(reference)
    assert [(c.code, c.partname, c.count, c.target) for c in report.changes] == [
        (c.code, c.partname, c.count, c.target) for c in expected.report.changes
    ]
    assert [(f.code, f.partname, f.message) for f in report.skipped] == [
        (f.code, f.partname, f.message) for f in expected.report.skipped
    ]
    Document(io.BytesIO(document.to_bytes()))
    return document


class DescribeInPlaceHyperlinkNormalization:
    def it_is_disabled_by_default(self):
        document = Document(io.BytesIO(package(document_parts(complex_field()))))
        before = _canonical(document.element)
        report = document.normalize_hyperlinks()
        assert not report.changed
        assert _canonical(document.element) == before

    @pytest.mark.parametrize(
        "body",
        [
            complex_field(),
            complex_field(r' HYPERLINK \l "_Toc1" \h '),
            complex_field(' HYPERLINK "https://example.test/a" \\h '),
            complex_field() + complex_field(' HYPERLINK "https://example.test/b" '),
            link_runs(),
            link_runs("<w:i/>"),
            complex_field().replace("<w:p>", "<w:p><w:ins>").replace("</w:p>", "</w:ins></w:p>"),
        ],
    )
    def it_matches_package_normalization(self, body: str):
        _compare(document_parts(body), hyperlink_fields=True, hyperlink_runs=True)

    def it_matches_package_normalization_when_selecting_hyperlinks(self):
        body = complex_field() + complex_field(' HYPERLINK "https://example.test/b" ')
        _compare(
            document_parts(body),
            hyperlink_fields=True,
            select_hyperlink=lambda target: target.address == "https://example.test/b",
        )

    def it_reuses_existing_hyperlink_relationships(self):
        parts = document_parts(complex_field())
        rels = etree.fromstring(parts["word/_rels/document.xml.rels"])
        etree.SubElement(
            rels,
            f"{{{R}}}Relationship",
            Id="rId77",
            Type=RT + "hyperlink",
            Target="https://example.test/doc",
            TargetMode="External",
        )
        parts["word/_rels/document.xml.rels"] = etree.tostring(rels)
        document = _compare(parts, hyperlink_fields=True)
        assert "rId77" in document.part.rels

    def it_normalizes_related_header_story_parts(self):
        parts = document_parts()
        rels = etree.fromstring(parts["word/_rels/document.xml.rels"])
        etree.SubElement(
            rels, f"{{{R}}}Relationship", Id="header99", Type=RT + "header", Target="header99.xml"
        )
        parts["word/_rels/document.xml.rels"] = etree.tostring(rels)
        parts["word/header99.xml"] = f'<w:hdr xmlns:w="{W}">{complex_field()}</w:hdr>'.encode()
        types = etree.fromstring(parts["[Content_Types].xml"])
        etree.SubElement(
            types,
            f"{{{CT}}}Override",
            PartName="/word/header99.xml",
            ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml",
        )
        parts["[Content_Types].xml"] = etree.tostring(types)
        document = Document(io.BytesIO(package(parts)))
        report = document.normalize_hyperlinks(hyperlink_fields=True)
        assert any(change.partname == "word/header99.xml" for change in report.changes)
        header = document.part.rels["header99"].target_part
        assert any(rel.reltype == RT_HYPERLINK for rel in header.rels.values())

    def it_passes_selector_targets(self):
        seen: list[HyperlinkTarget] = []
        document = Document(io.BytesIO(package(document_parts(complex_field()))))
        document.normalize_hyperlinks(
            hyperlink_fields=True, select_hyperlink=lambda t: seen.append(t) or True
        )
        assert [t.address for t in seen] == ["https://example.test/doc"]
