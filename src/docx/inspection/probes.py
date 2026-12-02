"""Built-in inspection probes paired with Document transforms."""

from __future__ import annotations

from collections.abc import Mapping

from docx.inspection.features import Predicate, ScanEvent
from docx.opc.constants import NAMESPACE

_W_NAMESPACES = (
    NAMESPACE.WML_MAIN,
    "http://purl.oclc.org/ooxml/wordprocessingml/main",
)
_HYPERLINK_PROBE_TAGS = frozenset(
    f"{{{ns}}}{name}"
    for ns in _W_NAMESPACES
    for name in ("hyperlink", "r", "fldChar", "instrText", "fldSimple", "p")
)
# Tag-name byte prefixes avoid false triggers on plain English prose like "hyperlink".
_HYPERLINK_BYTE_NEEDLES = (
    b":hyperlink",
    b"<hyperlink",
    b":fldChar",
    b"<fldChar",
    b":fldSimple",
    b"<fldSimple",
    b":instrText",
    b"<instrText",
)


def _word_tag(tag: str) -> str:
    for namespace in _W_NAMESPACES:
        prefix = f"{{{namespace}}}"
        if tag.startswith(prefix):
            return tag[len(prefix) :]
    return ""


class _FieldCommand:
    """Match the leading HYPERLINK token without retaining instruction text."""

    def __init__(self) -> None:
        self._length = 0
        self._done = False
        self.matched = False

    def feed(self, text: str) -> None:
        for char in text:
            if self._done:
                break
            if char.isspace():
                if self._length:
                    self.finish()
            elif self._length < len("HYPERLINK") and char.upper() == "HYPERLINK"[self._length]:
                self._length += 1
            else:
                self._done = True

    def finish(self) -> None:
        if not self._done:
            self.matched = self._length == len("HYPERLINK")
            self._done = True


class _HyperlinkNormalizationProbe:
    """Detect hyperlink fields or multi-run hyperlinks targeted by normalize_hyperlinks()."""

    tags = _HYPERLINK_PROBE_TAGS
    _byte_needles = _HYPERLINK_BYTE_NEEDLES

    def __init__(self) -> None:
        self._partname: str | None = None
        self._reset_part_state()

    def _reset_part_state(self) -> None:
        self.field_hyperlink = False
        self.split_hyperlink_runs = False
        self._stack: list[str] = []
        self._hyperlinks: list[tuple[int, int]] = []
        self._instruction = False
        self._fields: list[_FieldCommand] = []
        self._loose_command = _FieldCommand()

    def _finish_command(self, command: _FieldCommand) -> None:
        command.finish()
        self.field_hyperlink |= command.matched

    def _start(self, tag: str, attrs: Mapping[str, str]) -> None:
        name = _word_tag(tag)
        self._stack.append(name)
        if name == "hyperlink":
            self._hyperlinks.append((len(self._stack), 0))
        elif name == "r" and self._hyperlinks:
            depth, count = self._hyperlinks[-1]
            if len(self._stack) == depth + 1:
                self._hyperlinks[-1] = (depth, count + 1)
                self.split_hyperlink_runs |= count >= 1
        elif name == "fldChar":
            namespace = tag[: tag.index("}") + 1] if "}" in tag else ""
            kind = attrs.get(namespace + "fldCharType")
            if kind == "begin":
                self._fields.append(_FieldCommand())
            elif kind in ("separate", "end"):
                command = self._fields[-1] if self._fields else self._loose_command
                self._finish_command(command)
                if kind == "end":
                    if self._fields:
                        self._fields.pop()
                    self._loose_command = _FieldCommand()
        elif name == "instrText":
            self._instruction = True
        elif name == "fldSimple":
            namespace = tag[: tag.index("}") + 1] if "}" in tag else ""
            command = _FieldCommand()
            command.feed(attrs.get(namespace + "instr", ""))
            self._finish_command(command)
        elif name == "p":
            self._loose_command = _FieldCommand()

    def _end(self) -> None:
        name = self._stack.pop()
        if name == "hyperlink":
            self._hyperlinks.pop()
        elif name == "instrText":
            self._instruction = False
        elif name == "p":
            self._finish_command(self._loose_command)
            self._loose_command = _FieldCommand()

    def _data(self, text: str) -> None:
        if self._instruction:
            command = self._fields[-1] if self._fields else self._loose_command
            command.feed(text)
            self.field_hyperlink |= command.matched

    def __call__(self, event: ScanEvent) -> bool:
        if event.partname != self._partname:
            self._reset_part_state()
            self._partname = event.partname
        if event.kind == "start":
            self._start(event.tag, event.attributes)
        elif event.kind == "end":
            self._end()
        else:
            self._data(event.text)
        return self.field_hyperlink or self.split_hyperlink_runs


def hyperlink_normalization_probe() -> Predicate:
    """Return a probe that matches documents targeted by Document.normalize_hyperlinks().

    The probe is stateful: use each instance for a single ``inspect()`` call only.
    Reusing an instance may carry state over and produce false matches.
    """
    return _HyperlinkNormalizationProbe()
