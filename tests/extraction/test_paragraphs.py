"""Paragraph text, character conversion, and container coverage contracts."""

from __future__ import annotations

from docx import RevisionView
from docx.extraction import ParagraphContent

from .helpers import MC, M, ins, open_body, para, run


class DescribeParagraphText:
    def it_keeps_document_order_and_empty_paragraphs(self):
        doc = open_body(para(run("one")) + "<w:p/>" + para(run("two")))
        content = doc.extract_content()
        assert content.blocks == (
            ParagraphContent("one"),
            ParagraphContent(""),
            ParagraphContent("two"),
        )
        assert content.to_text() == "one\n\ntwo"

    def it_never_trims_paragraph_text(self):
        doc = open_body(para(run("  spaced  ")))
        assert doc.extract_content().blocks[0] == ParagraphContent("  spaced  ")

    def it_converts_run_inner_content_characters(self):
        body = para(
            "<w:r><w:t>a</w:t><w:tab/><w:t>b</w:t><w:cr/><w:t>c</w:t>"
            '<w:br/><w:t>d</w:t><w:br w:type="page"/><w:t>e</w:t>'
            "<w:noBreakHyphen/><w:t>f</w:t><w:softHyphen/><w:t>g</w:t>"
            "<w:ptab/><w:t>h</w:t></w:r>"
        )
        assert open_body(body).extract_content().to_text() == "a\tb\nc\nde-fg\th"

    def it_reads_hyperlink_display_text(self):
        body = para(
            run("go "),
            '<w:hyperlink r:id="rId1" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            + run("link")
            + "</w:hyperlink>",
        )
        assert open_body(body).extract_content().to_text() == "go link"

    def it_treats_inline_containers_as_transparent(self):
        inner = run("x")
        body = para(
            f"<w:smartTag>{inner}</w:smartTag>",
            f"<w:dir>{inner}</w:dir>",
            f"<w:bdo>{inner}</w:bdo>",
            f'<w:customXml w:element="e">{inner}</w:customXml>',
            f"<w:sdt><w:sdtPr/><w:sdtContent>{inner}</w:sdtContent></w:sdt>",
        )
        assert open_body(body).extract_content().to_text() == "xxxxx"

    def it_reads_block_level_sdt_and_custom_xml_paragraphs(self):
        body = (
            para(run("before"))
            + f"<w:sdt><w:sdtPr/><w:sdtContent>{para(run('inside'))}</w:sdtContent></w:sdt>"
            + f'<w:customXml w:element="e">{para(run("wrapped"))}</w:customXml>'
            + para(run("after"))
        )
        assert open_body(body).extract_content().to_text() == "before\ninside\nwrapped\nafter"

    def it_reads_paragraphs_inside_block_level_revision_wrappers(self):
        body = ins(para(run("kept"))) + para(run("plain"))
        doc = open_body(body)
        assert doc.extract_content().to_text() == "kept\nplain"
        assert doc.extract_content(view=RevisionView.ORIGINAL).to_text() == "plain"


class DescribeMathAndRuby:
    def it_reports_inline_math_content(self):
        math = "<m:oMath><m:r><m:t>1+1</m:t></m:r></m:oMath>"
        body = para(run("x="), math)
        content = open_body(body, extra_ns=f' xmlns:m="{M}"').extract_content()
        assert content.to_text() == "x="
        assert [f.code for f in content.findings] == ["skipped_content"]

    def it_reports_block_level_math(self):
        math = "<m:oMathPara><m:oMath><m:r><m:t>2</m:t></m:r></m:oMath></m:oMathPara>"
        body = para(run("a")) + math
        content = open_body(body, extra_ns=f' xmlns:m="{M}"').extract_content()
        assert content.to_text() == "a"
        assert [f.code for f in content.findings] == ["skipped_content"]

    def it_does_not_report_empty_math(self):
        math = "<m:oMath><m:r><m:t></m:t></m:r></m:oMath>"
        content = open_body(para(math), extra_ns=f' xmlns:m="{M}"').extract_content()
        assert content.findings == ()

    def it_reads_ruby_base_text_without_the_annotation(self):
        ruby = (
            "<w:ruby><w:rubyPr/><w:rt>"
            + run("kan")
            + "</w:rt><w:rubyBase>"
            + run("漢")
            + "</w:rubyBase></w:ruby>"
        )
        content = open_body(para(f"<w:r>{ruby}</w:r>")).extract_content()
        assert content.to_text() == "漢"
        assert content.findings == ()


class DescribeSkippedContent:
    def it_skips_text_box_content_with_a_finding(self):
        txbx = f"<w:txbxContent>{para(run('hidden'))}</w:txbxContent>"
        body = para(run("visible"), f"<w:r><w:pict>{txbx}</w:pict></w:r>")
        content = open_body(body).extract_content()
        assert content.to_text() == "visible"
        assert [f.code for f in content.findings] == ["skipped_content"]

    def it_does_not_report_empty_text_boxes(self):
        txbx = f"<w:txbxContent>{para(run(''))}</w:txbxContent>"
        body = para(f"<w:r><w:pict>{txbx}</w:pict></w:r>")
        assert open_body(body).extract_content().findings == ()

    def it_never_reads_alternate_content_choice_and_fallback_together(self):
        choice = '<mc:Choice Requires="wps"><w:r><w:t>dup</w:t></w:r></mc:Choice>'
        fallback = "<mc:Fallback><w:r><w:t>dup</w:t></w:r></mc:Fallback>"
        body = para(
            run("a"), f"<mc:AlternateContent>{choice}{fallback}</mc:AlternateContent>", run("b")
        )
        content = open_body(body, extra_ns=f' xmlns:mc="{MC}"').extract_content()
        assert content.to_text() == "ab"
        assert [f.code for f in content.findings] == ["skipped_content"]

    def it_reports_alt_chunk(self):
        body = (
            para(run("a"))
            + '<w:altChunk r:id="rId1" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"/>'
        )
        content = open_body(body).extract_content()
        assert content.to_text() == "a"
        assert [f.code for f in content.findings] == ["skipped_content"]

    def it_reports_unrecognized_elements_that_carry_text(self):
        body = para(run("a"), f"<w:unknownWrapper>{run('lost')}</w:unknownWrapper>")
        content = open_body(body).extract_content()
        assert content.to_text() == "a"
        assert [f.code for f in content.findings] == ["skipped_content"]
