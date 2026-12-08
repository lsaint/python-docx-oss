"""Field state machine contracts: code suppression, nesting, balance, views."""

from __future__ import annotations

from docx import RevisionView

from .helpers import (
    complex_field,
    del_run,
    dele,
    fld_char,
    ins,
    instr,
    open_body,
    para,
    run,
)


class DescribeFields:
    def it_outputs_fld_simple_result_without_instruction(self):
        body = para(f'<w:fldSimple w:instr=" PAGE ">{run("3")}</w:fldSimple>')
        assert open_body(body).extract_content().to_text() == "3"

    def it_suppresses_complex_field_code(self):
        body = para(run("a"), complex_field(" REF bookmark ", run("result")), run("b"))
        assert open_body(body).extract_content().to_text() == "aresultb"

    def it_outputs_nothing_for_a_field_without_separator(self):
        body = para(fld_char("begin"), instr(" PAGE "), fld_char("end"), run("after"))
        assert open_body(body).extract_content().to_text() == "after"

    def it_supports_nested_fields(self):
        inner = complex_field(" PAGE ", run("2"))
        outer = (
            fld_char("begin")
            + instr(" IF ")
            + fld_char("separate")
            + inner
            + run("!")
            + fld_char("end")
        )
        assert open_body(para(outer)).extract_content().to_text() == "2!"

    def it_suppresses_inner_field_results_inside_an_outer_code_region(self):
        inner = complex_field(" MERGEFIELD x ", run("INNER"))
        outer = (
            fld_char("begin")
            + instr(" IF ")
            + inner
            + instr(' = 1 "y" ')
            + fld_char("separate")
            + run("RESULT")
            + fld_char("end")
        )
        body = para(run("A"), outer, run("B"))
        assert open_body(body).extract_content().to_text() == "ARESULTB"

    def it_ignores_fld_char_without_type_and_reports(self):
        body = para(run("A"), "<w:r><w:fldChar/></w:r>", run("B"))
        content = open_body(body).extract_content()
        assert content.to_text() == "AB"
        assert [f.code for f in content.findings] == ["unbalanced_field"]

    def it_runs_the_state_machine_across_paragraphs(self):
        body = (
            para(fld_char("begin"), instr(" TOC "))
            + para(fld_char("separate"), run("entry"))
            + para(run("tail"), fld_char("end"))
            + para(run("next"))
        )
        assert open_body(body).extract_content().to_text() == "\nentry\ntail\nnext"

    def it_reports_unbalanced_separate_and_end(self):
        body = para(fld_char("separate"), run("a"), fld_char("end"))
        content = open_body(body).extract_content()
        assert content.to_text() == "a"
        assert [f.code for f in content.findings] == ["unbalanced_field", "unbalanced_field"]

    def it_reports_unclosed_field_and_suppresses_its_code_region(self):
        body = para(fld_char("begin"), instr(" TOC "), run("leak")) + para(run("next"))
        content = open_body(body).extract_content()
        assert content.to_text() == "\n"
        assert [f.code for f in content.findings] == ["unbalanced_field"]

    def it_never_outputs_instruction_text_in_either_view(self):
        body = para(fld_char("begin"), instr(" SECRET "), fld_char("end"))
        doc = open_body(body)
        assert doc.extract_content().to_text() == ""
        assert doc.extract_content(view=RevisionView.ORIGINAL).to_text() == ""


class DescribeFieldsUnderRevisions:
    def it_reads_an_inserted_toc_only_in_current_view(self):
        toc = complex_field(" TOC \\o ", run("entry"))
        body = para(ins(toc)) + para(run("after"))
        doc = open_body(body)
        assert doc.extract_content().to_text() == "entry\nafter"
        assert doc.extract_content(view=RevisionView.ORIGINAL).to_text() == "\nafter"

    def it_reads_a_deleted_field_only_in_original_view(self):
        field = (
            fld_char("begin")
            + instr(" PAGE ")
            + fld_char("separate")
            + del_run("7")
            + fld_char("end")
        )
        body = para(dele(field)) + para(run("after"))
        doc = open_body(body)
        assert doc.extract_content().to_text() == "\nafter"
        assert doc.extract_content(view=RevisionView.ORIGINAL).to_text() == "7\nafter"

    def it_interprets_field_structure_regardless_of_revision_liveness(self):
        # -- begin is inserted; separate/end are not. Both views see one field. --
        body = para(
            ins(fld_char("begin"), instr(" PAGE ")),
            fld_char("separate"),
            run("9"),
            fld_char("end"),
            run("tail"),
        )
        doc = open_body(body)
        assert doc.extract_content().to_text() == "9tail"
        assert doc.extract_content(view=RevisionView.ORIGINAL).to_text() == "9tail"

    def it_keeps_field_structure_even_when_the_begin_is_deleted(self):
        # -- structure is view-independent: the open code region suppresses text --
        body = para(dele(fld_char("begin"), instr(" PAGE "))) + para(run("safe"))
        doc = open_body(body)
        for view in (RevisionView.CURRENT, RevisionView.ORIGINAL):
            content = doc.extract_content(view=view)
            assert content.to_text() == "\n"
            assert [f.code for f in content.findings] == ["unbalanced_field"]
