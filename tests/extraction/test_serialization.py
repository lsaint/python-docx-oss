"""Text serialization contracts: exact strings for both layouts and options."""

from __future__ import annotations

from docx import TextFormat
from docx.extraction import DocumentContent

from .helpers import open_body, para, run, tbl, tc, tr


def extract(body: str) -> DocumentContent:
    return open_body(body).extract_content()


class DescribePhysicalLayout:
    def it_uses_default_separators(self):
        body = para(run("p1")) + tbl(
            tr(tc(para(run("a")), para(run("b"))), tc(para(run("c")))), cols=2
        )
        assert extract(body).to_text() == "p1\na\nb\tc"

    def it_honors_custom_separators(self):
        body = (
            para(run("p1"))
            + para(run("p2"))
            + tbl(tr(tc(para(run("a")), para(run("b"))), tc(para(run("c")))), cols=2)
        )
        format = TextFormat(
            block_separator="|",
            cell_separator=";",
            row_separator="/",
            cell_paragraph_separator=" ",
        )
        assert extract(body).to_text(format) == "p1|p2|a b;c"

    def it_skips_empty_paragraphs_at_every_level_but_keeps_positions(self):
        body = (
            "<w:p/>"
            + para(run("p1"))
            + "<w:p/>"
            + tbl(tr(tc("<w:p/>", para(run("a")), "<w:p/>"), tc("<w:p/>")), cols=2)
        )
        format = TextFormat(skip_empty_paragraphs=True)
        assert extract(body).to_text(format) == "p1\na\t"

    def it_keeps_empty_paragraphs_by_default(self):
        body = "<w:p/>" + tbl(tr(tc("<w:p/>"), tc("<w:p/>")), cols=2)
        assert extract(body).to_text() == "\n\t"

    def it_serializes_nested_tables_recursively_with_the_same_format(self):
        inner = tbl(tr(tc(para(run("x"))), tc(para(run("y")))), cols=2)
        outer = tbl(tr(tc(para(run("top")), inner)), cols=1)
        format = TextFormat(cell_separator=",", cell_paragraph_separator=" ")
        assert extract(outer).to_text(format) == "top x,y"

    def it_outputs_empty_string_for_an_empty_table(self):
        assert extract(tbl(cols=2)).to_text() == ""


class DescribeGridLayout:
    def it_outputs_origin_text_once_at_top_left(self):
        rows = tr(tc(para(run("origin")), vmerge="restart", span=2), tc(para(run("r")))) + tr(
            tc(vmerge="continue", span=2), tc(para(run("s")))
        )
        format = TextFormat(table_layout="grid")
        assert extract(tbl(rows, cols=3)).to_text(format) == "origin\t\tr\n\t\ts"

    def it_keeps_column_alignment_with_none_positions(self):
        rows = tr(tc(para(run("a"))), before=1) + tr(tc(para(run("b"))))
        format = TextFormat(table_layout="grid")
        assert extract(tbl(rows, cols=3)).to_text(format) == "\ta\t\nb\t\t"

    def it_skips_empty_paragraphs_inside_cells_in_grid_layout(self):
        rows = tr(tc("<w:p/>", para(run("a"))), tc("<w:p/>"))
        format = TextFormat(table_layout="grid", skip_empty_paragraphs=True)
        assert extract(tbl(rows, cols=2)).to_text(format) == "a\t"


class DescribeDeterminism:
    def it_produces_identical_output_for_repeated_calls(self):
        body = para(run("a")) + tbl(tr(tc(para(run("b")))), cols=1)
        content = extract(body)
        assert content.to_text() == content.to_text()
        assert content.to_text(TextFormat(table_layout="grid")) == content.to_text(
            TextFormat(table_layout="grid")
        )
