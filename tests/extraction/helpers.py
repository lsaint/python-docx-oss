"""Synthetic OOXML fixtures for extraction contracts."""

from __future__ import annotations

import io

from docx import Document
from docx.document import Document as DocumentObject
from tests.inspection.helpers import members, package

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"

_REV_ATTRS = 'w:id="90" w:author="tester" w:date="2024-01-01T00:00:00Z"'
INS_MARK = f"<w:ins {_REV_ATTRS}/>"
DEL_MARK = f"<w:del {_REV_ATTRS}/>"


def document_bytes(body: str, *, extra_ns: str = "") -> bytes:
    story = f'<w:document xmlns:w="{W}"{extra_ns}><w:body>{body}</w:body></w:document>'.encode()
    parts = members()
    parts["word/document.xml"] = story
    return package(parts)


def open_body(body: str, *, extra_ns: str = "") -> DocumentObject:
    return Document(io.BytesIO(document_bytes(body, extra_ns=extra_ns)))


def run(text: str) -> str:
    return f'<w:r><w:t xml:space="preserve">{text}</w:t></w:r>'


def del_run(text: str) -> str:
    return f'<w:r><w:delText xml:space="preserve">{text}</w:delText></w:r>'


def para(*content: str) -> str:
    return f"<w:p>{''.join(content)}</w:p>"


def pmark(mark: str) -> str:
    return f"<w:pPr><w:rPr>{mark}</w:rPr></w:pPr>"


def ins(*content: str) -> str:
    return f"<w:ins {_REV_ATTRS}>{''.join(content)}</w:ins>"


def dele(*content: str) -> str:
    return f"<w:del {_REV_ATTRS}>{''.join(content)}</w:del>"


def move_to(*content: str) -> str:
    return f"<w:moveTo {_REV_ATTRS}>{''.join(content)}</w:moveTo>"


def move_from(*content: str) -> str:
    return f"<w:moveFrom {_REV_ATTRS}>{''.join(content)}</w:moveFrom>"


def tc(*blocks: str, span: int = 1, vmerge: str | None = None, pr: str = "") -> str:
    props = ""
    if span > 1:
        props += f'<w:gridSpan w:val="{span}"/>'
    if vmerge == "restart":
        props += '<w:vMerge w:val="restart"/>'
    elif vmerge == "continue":
        props += "<w:vMerge/>"
    props += pr
    tcPr = f"<w:tcPr>{props}</w:tcPr>" if props else ""
    return f"<w:tc>{tcPr}{''.join(blocks) or '<w:p/>'}</w:tc>"


def tr(*cells: str, before: int = 0, after: int = 0, mark: str = "") -> str:
    props = ""
    if before:
        props += f'<w:gridBefore w:val="{before}"/>'
    if after:
        props += f'<w:gridAfter w:val="{after}"/>'
    props += mark
    trPr = f"<w:trPr>{props}</w:trPr>" if props else ""
    return f"<w:tr>{trPr}{''.join(cells)}</w:tr>"


def tbl(*rows: str, cols: int | None = None) -> str:
    grid = "" if cols is None else "<w:tblGrid>" + "<w:gridCol/>" * cols + "</w:tblGrid>"
    return f"<w:tbl><w:tblPr/>{grid}{''.join(rows)}</w:tbl>"


def fld_char(kind: str) -> str:
    return f'<w:r><w:fldChar w:fldCharType="{kind}"/></w:r>'


def instr(text: str) -> str:
    return f'<w:r><w:instrText xml:space="preserve">{text}</w:instrText></w:r>'


def complex_field(instruction: str, *result: str) -> str:
    return (
        fld_char("begin")
        + instr(instruction)
        + fld_char("separate")
        + "".join(result)
        + fld_char("end")
    )
