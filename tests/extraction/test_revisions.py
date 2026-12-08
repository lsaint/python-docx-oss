"""Revision view contracts: content, paragraph marks, rows, cells, merging."""

from __future__ import annotations

import pytest

from docx import RevisionView
from docx.extraction import ParagraphContent

from .helpers import (
    DEL_MARK,
    INS_MARK,
    del_run,
    dele,
    ins,
    move_from,
    move_to,
    open_body,
    para,
    pmark,
    run,
    tbl,
    tc,
    tr,
)


class DescribeContentViews:
    def it_reads_inserted_runs_only_in_current(self):
        body = para(run("base"), ins(run("added")))
        doc = open_body(body)
        assert doc.extract_content().to_text() == "baseadded"
        assert doc.extract_content(view=RevisionView.ORIGINAL).to_text() == "base"

    def it_reads_deleted_runs_only_in_original(self):
        body = para(run("base"), dele(del_run("removed")))
        doc = open_body(body)
        assert doc.extract_content().to_text() == "base"
        assert doc.extract_content(view=RevisionView.ORIGINAL).to_text() == "baseremoved"

    def it_treats_moves_like_insert_and_delete(self):
        body = para(move_from(del_run("old")), run("|"), move_to(run("new")))
        doc = open_body(body)
        assert doc.extract_content().to_text() == "|new"
        assert doc.extract_content(view=RevisionView.ORIGINAL).to_text() == "old|"

    def it_drops_content_when_any_enclosing_revision_is_dead(self):
        body = para(ins(dele(del_run("both"))))
        doc = open_body(body)
        assert doc.extract_content().to_text() == ""
        assert doc.extract_content(view=RevisionView.ORIGINAL).to_text() == ""

    def it_ignores_property_changes_and_range_markers(self):
        body = para(
            '<w:moveFromRangeStart w:id="1" w:name="m"/>',
            run("a"),
            '<w:r><w:rPr><w:rPrChange w:id="2" w:author="t" w:date="2024-01-01T00:00:00Z">'
            "<w:rPr/></w:rPrChange></w:rPr><w:t>b</w:t></w:r>",
            '<w:moveFromRangeEnd w:id="1"/>',
        )
        doc = open_body(body)
        assert doc.extract_content().to_text() == "ab"
        assert doc.extract_content(view=RevisionView.ORIGINAL).to_text() == "ab"
        assert doc.extract_content().findings == ()


class DescribeParagraphMarkMerge:
    def it_merges_when_the_mark_is_deleted_in_current(self):
        body = para(pmark(DEL_MARK), run("one")) + para(run("two"))
        doc = open_body(body)
        assert doc.extract_content().blocks == (ParagraphContent("onetwo"),)
        assert doc.extract_content(view=RevisionView.ORIGINAL).blocks == (
            ParagraphContent("one"),
            ParagraphContent("two"),
        )

    def it_merges_when_the_mark_is_inserted_in_original(self):
        body = para(pmark(INS_MARK), run("one")) + para(run("two"))
        doc = open_body(body)
        assert doc.extract_content().blocks == (
            ParagraphContent("one"),
            ParagraphContent("two"),
        )
        assert doc.extract_content(view=RevisionView.ORIGINAL).blocks == (
            ParagraphContent("onetwo"),
        )

    def it_merges_chains_to_a_fixed_point(self):
        body = para(pmark(DEL_MARK), run("A")) + para(pmark(DEL_MARK), run("B")) + para(run("C"))
        assert open_body(body).extract_content().blocks == (ParagraphContent("ABC"),)

    def it_contributes_empty_string_for_a_fully_deleted_paragraph(self):
        body = dele(para(pmark(DEL_MARK), del_run("gone"))) + para(run("next"))
        doc = open_body(body)
        assert doc.extract_content().blocks == (ParagraphContent("next"),)
        assert doc.extract_content(view=RevisionView.ORIGINAL).blocks == (
            ParagraphContent("gone"),
            ParagraphContent("next"),
        )

    def it_skips_non_block_elements_when_finding_the_next_sibling(self):
        body = (
            para(pmark(DEL_MARK), run("one"))
            + '<w:bookmarkStart w:id="1" w:name="b"/><w:proofErr w:type="spellStart"/>'
            + '<w:bookmarkEnd w:id="1"/>'
            + para(run("two"))
        )
        assert open_body(body).extract_content().blocks == (ParagraphContent("onetwo"),)

    def it_stops_at_a_table_and_reports(self):
        table = tbl(tr(tc(para(run("cell")))), cols=1)
        body = para(pmark(DEL_MARK), run("one")) + table + para(run("two"))
        content = open_body(body).extract_content()
        assert content.blocks[0] == ParagraphContent("one")
        assert content.blocks[2] == ParagraphContent("two")
        assert [f.code for f in content.findings] == ["unsupported_revision_structure"]

    def it_stops_at_the_end_of_the_body_and_reports(self):
        body = para(run("one")) + para(pmark(DEL_MARK), run("two"))
        content = open_body(body).extract_content()
        assert content.blocks == (ParagraphContent("one"), ParagraphContent("two"))
        assert [f.code for f in content.findings] == ["unsupported_revision_structure"]

    def it_stops_at_the_end_of_a_cell_and_reports(self):
        cell = tc(para(pmark(DEL_MARK), run("one")))
        content = open_body(tbl(tr(cell), cols=1)).extract_content()
        assert [f.code for f in content.findings] == ["unsupported_revision_structure"]

    def it_stops_across_a_container_boundary_and_reports(self):
        body = (
            para(pmark(DEL_MARK), run("one"))
            + f"<w:sdt><w:sdtPr/><w:sdtContent>{para(run('two'))}</w:sdtContent></w:sdt>"
        )
        content = open_body(body).extract_content()
        assert content.blocks == (ParagraphContent("one"), ParagraphContent("two"))
        assert [f.code for f in content.findings] == ["unsupported_revision_structure"]


class DescribeCombinedMarks:
    @pytest.mark.parametrize("view", [RevisionView.CURRENT, RevisionView.ORIGINAL])
    def it_merges_when_the_mark_is_both_inserted_and_deleted(self, view: RevisionView):
        body = para(pmark(INS_MARK + DEL_MARK), run("one")) + para(run("two"))
        content = open_body(body).extract_content(view=view)
        assert content.blocks == (ParagraphContent("onetwo"),)
        assert content.findings == ()

    @pytest.mark.parametrize("view", [RevisionView.CURRENT, RevisionView.ORIGINAL])
    def it_filters_rows_marked_both_inserted_and_deleted(self, view: RevisionView):
        rows = tr(tc(para(run("plain")))) + tr(tc(para(run("row"))), mark=INS_MARK + DEL_MARK)
        content = open_body(tbl(rows, cols=1)).extract_content(view=view)
        assert content.to_text() == "plain"
        assert content.findings == ()


class DescribeRowAndCellRevisions:
    def it_filters_inserted_and_deleted_rows_by_view(self):
        rows = (
            tr(tc(para(run("plain"))))
            + tr(tc(para(run("added"))), mark=INS_MARK)
            + tr(tc(para(run("removed"))), mark=DEL_MARK)
        )
        doc = open_body(tbl(rows, cols=1))
        current = doc.extract_content()
        original = doc.extract_content(view=RevisionView.ORIGINAL)
        assert current.to_text() == "plain\nadded"
        assert original.to_text() == "plain\nremoved"

    def it_keeps_cells_with_cell_level_revisions_and_reports(self):
        cell = tc(
            para(run("x")), pr='<w:cellIns w:id="3" w:author="t" w:date="2024-01-01T00:00:00Z"/>'
        )
        doc = open_body(tbl(tr(cell), cols=1))
        for view in (RevisionView.CURRENT, RevisionView.ORIGINAL):
            content = doc.extract_content(view=view)
            assert content.to_text() == "x"
            assert [f.code for f in content.findings] == ["unsupported_revision_structure"]

    @pytest.mark.parametrize("view", [RevisionView.CURRENT, RevisionView.ORIGINAL])
    def it_does_not_report_cell_revisions_in_filtered_rows(self, view: RevisionView):
        mark = DEL_MARK if view is RevisionView.CURRENT else INS_MARK
        cell = tc(
            para(run("x")), pr='<w:cellDel w:id="3" w:author="t" w:date="2024-01-01T00:00:00Z"/>'
        )
        doc = open_body(tbl(tr(cell, mark=mark), cols=1))
        content = doc.extract_content(view=view)
        assert content.to_text() == ""
        assert content.findings == ()
