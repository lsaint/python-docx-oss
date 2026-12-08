"""Table structure contracts: physical cells, grid, merges, view rebuilding."""

from __future__ import annotations

from docx import RevisionView
from docx.extraction import DocumentContent, ParagraphContent, TableContent

from .helpers import DEL_MARK, dele, open_body, para, run, tbl, tc, tr


def first_table(content: DocumentContent) -> TableContent:
    table = content.blocks[0]
    assert isinstance(table, TableContent)
    return table


class DescribePhysicalStructure:
    def it_keeps_nested_tables_as_cell_blocks(self):
        inner = tbl(tr(tc(para(run("deep")))), cols=1)
        outer = tbl(tr(tc(para(run("top")), inner)), cols=1)
        table = first_table(open_body(outer).extract_content())
        cell = table.rows[0].cells[0]
        assert cell.blocks == (ParagraphContent("top"), first_table_of(inner))
        assert table.column_count == 1

    def it_lists_each_physical_cell_once(self):
        row = tr(tc(para(run("wide")), span=2), tc(para(run("end"))))
        table = first_table(open_body(tbl(row, cols=3)).extract_content())
        assert [c.grid_span for c in table.rows[0].cells] == [2, 1]
        assert table.rows[0].cells[0].blocks == (ParagraphContent("wide"),)

    def it_keeps_multiple_and_empty_paragraphs_in_cells(self):
        cell = tc(para(run("a")), "<w:p/>", para(run("b")))
        table = first_table(open_body(tbl(tr(cell), cols=1)).extract_content())
        assert table.rows[0].cells[0].blocks == (
            ParagraphContent("a"),
            ParagraphContent(""),
            ParagraphContent("b"),
        )


def first_table_of(xml: str) -> TableContent:
    return first_table(open_body(xml).extract_content())


class DescribeGrid:
    def it_references_one_object_across_a_horizontal_merge(self):
        row = tr(tc(para(run("wide")), span=2), tc(para(run("end"))))
        table = first_table(open_body(tbl(row, cols=3)).extract_content())
        grid = table.grid()
        assert grid[0][0] is grid[0][1]
        assert grid[0][2] is table.rows[0].cells[1]

    def it_references_the_origin_for_vertical_continuations(self):
        rows = tr(tc(para(run("origin")), vmerge="restart"), tc(para(run("x")))) + tr(
            tc(vmerge="continue"), tc(para(run("y")))
        )
        table = first_table(open_body(tbl(rows, cols=2)).extract_content())
        grid = table.grid()
        origin = table.rows[0].cells[0]
        assert grid[1][0] is origin
        assert table.rows[1].cells[0].vertical_merge == "continue"
        assert table.rows[1].cells[0].blocks == (ParagraphContent(""),)
        assert origin.vertical_merge == "restart"

    def it_pads_grid_before_after_and_short_rows_with_none(self):
        rows = tr(tc(para(run("a"))), before=1, after=1) + tr(tc(para(run("b"))))
        table = first_table(open_body(tbl(rows, cols=3)).extract_content())
        grid = table.grid()
        assert grid[0] == (None, table.rows[0].cells[0], None)
        assert grid[1] == (table.rows[1].cells[0], None, None)
        assert table.rows[0].grid_before == 1
        assert table.rows[0].grid_after == 1

    def it_reports_no_finding_for_short_rows(self):
        rows = tr(tc(para(run("a"))))
        content = open_body(tbl(rows, cols=3)).extract_content()
        assert content.findings == ()

    def it_widens_column_count_and_reports_for_overwide_rows(self):
        rows = tr(tc(para(run("a")), span=2), tc(para(run("b"))))
        content = open_body(tbl(rows, cols=2)).extract_content()
        table = first_table(content)
        assert table.column_count == 3
        assert [f.code for f in content.findings] == ["table_grid_mismatch"]

    def it_reports_missing_tbl_grid(self):
        rows = tr(tc(para(run("a"))), tc(para(run("b"))))
        content = open_body(tbl(rows)).extract_content()
        table = first_table(content)
        assert table.column_count == 2
        assert [f.code for f in content.findings] == ["table_grid_mismatch"]


class DescribeRevisionWrappedCells:
    def it_excludes_dead_wrapped_cells_from_row_width_and_offsets(self):
        row = tr(dele(tc(para(run("gone")))), tc(para(run("kept"))))
        doc = open_body(tbl(row, cols=1))
        current = doc.extract_content()
        table = first_table(current)
        assert current.to_text() == "kept"
        assert current.findings == ()
        assert table.column_count == 1
        assert table.grid()[0][0] is table.rows[0].cells[0]
        original = doc.extract_content(view=RevisionView.ORIGINAL)
        assert original.to_text() == "gone\tkept"
        assert [f.code for f in original.findings] == ["table_grid_mismatch"]

    def it_does_not_report_grid_mismatch_for_filtered_tables(self):
        wide = tbl(tr(tc(para(run("a")), span=2)), cols=1)
        doc = open_body(dele(wide))
        assert doc.extract_content().findings == ()
        original = doc.extract_content(view=RevisionView.ORIGINAL)
        assert [f.code for f in original.findings] == ["table_grid_mismatch"]


class DescribeVerticalMergeRebuilding:
    def it_promotes_the_first_surviving_continue_when_the_origin_row_is_deleted(self):
        rows = (
            tr(tc(para(run("origin")), vmerge="restart"), mark=DEL_MARK)
            + tr(tc(para(run("promoted")), vmerge="continue"))
            + tr(tc(vmerge="continue"))
        )
        content = open_body(tbl(rows, cols=1)).extract_content()
        table = first_table(content)
        assert len(table.rows) == 2
        assert table.rows[0].cells[0].vertical_merge == "restart"
        assert table.rows[0].cells[0].blocks == (ParagraphContent("promoted"),)
        assert table.rows[1].cells[0].vertical_merge == "continue"
        assert table.grid()[1][0] is table.rows[0].cells[0]
        assert content.findings == ()

    def it_reports_orphan_continuations_and_treats_them_as_origins(self):
        rows = tr(tc(para(run("orphan")), vmerge="continue")) + tr(tc(vmerge="continue"))
        content = open_body(tbl(rows, cols=1)).extract_content()
        table = first_table(content)
        assert table.rows[0].cells[0].vertical_merge == "restart"
        assert table.rows[1].cells[0].vertical_merge == "continue"
        assert [f.code for f in content.findings] == ["orphan_vertical_merge"]

    def it_reports_a_continuation_with_mismatched_span(self):
        rows = tr(tc(para(run("origin")), vmerge="restart", span=1), tc(para(run("x")))) + tr(
            tc(para(run("wide")), vmerge="continue", span=2)
        )
        content = open_body(tbl(rows, cols=2)).extract_content()
        table = first_table(content)
        assert table.rows[1].cells[0].vertical_merge == "restart"
        assert [f.code for f in content.findings] == ["orphan_vertical_merge"]

    def it_reports_hidden_content_in_continuation_cells(self):
        rows = tr(tc(para(run("origin")), vmerge="restart")) + tr(
            tc(para(run("hidden")), vmerge="continue")
        )
        content = open_body(tbl(rows, cols=1)).extract_content()
        assert [f.code for f in content.findings] == ["merged_cell_content_hidden"]
        # -- physical view still exposes the continuation's own content --
        table = first_table(content)
        assert table.rows[1].cells[0].blocks == (ParagraphContent("hidden"),)

    def it_ends_a_chain_when_a_plain_cell_interrupts_it(self):
        rows = (
            tr(tc(para(run("origin")), vmerge="restart"))
            + tr(tc(para(run("plain"))))
            + tr(tc(para(run("orphan")), vmerge="continue"))
        )
        content = open_body(tbl(rows, cols=1)).extract_content()
        table = first_table(content)
        assert table.rows[2].cells[0].vertical_merge == "restart"
        assert [f.code for f in content.findings] == ["orphan_vertical_merge"]

    def it_keeps_chains_across_filtered_rows(self):
        rows = (
            tr(tc(para(run("origin")), vmerge="restart"))
            + tr(tc(para(run("added")), vmerge="continue"), mark=DEL_MARK)
            + tr(tc(vmerge="continue"))
        )
        doc = open_body(tbl(rows, cols=1))
        current = first_table(doc.extract_content())
        assert current.rows[1].cells[0].vertical_merge == "continue"
        assert current.grid()[1][0] is current.rows[0].cells[0]
        original = first_table(doc.extract_content(view=RevisionView.ORIGINAL))
        assert len(original.rows) == 3
        assert original.rows[2].cells[0].vertical_merge == "continue"
