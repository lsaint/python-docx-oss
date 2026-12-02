"""Explicit, policy-driven pre-open repairs; missing content is never guessed."""

from __future__ import annotations

import io
import posixpath
import warnings
from dataclasses import dataclass
from typing import Literal
from urllib.parse import unquote
from zipfile import ZipFile

from lxml import etree

from docx.inspection import Finding, PackageInspection, inspect
from docx.inspection.reader import (
    CT_NS,
    REL_NS,
    relationship_kind,
    relationship_source,
    resolve_target,
)
from docx.inspection.source import PackageSource
from docx.transforms.package import finish, parse_xml, snapshot, unchanged, xml_bytes
from docx.transforms.result import Change, TransformationResult

_CUSTOM_XML_REL_KINDS = frozenset(("customXml", "customXmlProps"))
_PART_CONTENT_ERRORS = frozenset(("empty_xml_part", "unparseable_xml_part", "unreadable_part"))
_RELS_ERRORS = frozenset(("empty_xml_part", "unparseable_xml_part", "invalid_relationships"))
_CUSTOM_XML_MODES = frozenset(("off", "fill_empty", "remove_broken"))


@dataclass(frozen=True)
class RepairPolicy:
    """Explicit opt-in rules for pre-open package repair."""

    custom_xml: Literal["off", "fill_empty", "remove_broken"] = "off"

    def __post_init__(self) -> None:
        if self.custom_xml not in _CUSTOM_XML_MODES:
            raise ValueError(f"Unsupported custom_xml repair mode: {self.custom_xml!r}")


def _rels_path_for(partname: str) -> str:
    directory, filename = posixpath.split(partname)
    return posixpath.join(directory, "_rels", f"{filename}.rels")


def _custom_xml_scope(before: PackageInspection) -> tuple[set[str], set[str]]:
    """Return known customXml parts and parts referenced by customXml relationships."""
    by_rel_target = {
        rel.target
        for rel in before.inventory.relationships
        if not rel.external and relationship_kind(rel.relationship_type) in _CUSTOM_XML_REL_KINDS
    }
    in_custom_xml_dir = {
        part.partname
        for part in before.inventory.parts
        if part.partname.startswith("customXml/") and relationship_source(part.partname) is None
    }
    return by_rel_target | in_custom_xml_dir, by_rel_target


def _fill_empty_custom_xml(original: bytes, before: PackageInspection) -> TransformationResult:
    incoming: dict[str, set[str]] = {}
    for rel in before.inventory.relationships:
        if not rel.external:
            incoming.setdefault(rel.target, set()).add(relationship_kind(rel.relationship_type))
    data_parts = {
        part.partname
        for part in before.inventory.parts
        if incoming.get(part.partname) == {"customXml"}
        and part.content_type in ("application/xml", "text/xml")
    }
    errors = tuple(
        finding
        for finding in before.findings
        if finding.code != "empty_xml_part" or finding.partname not in data_parts
    )
    if errors:
        return unchanged(original, before, errors=errors)
    replacements = {
        finding.partname: b'<?xml version="1.0" encoding="UTF-8"?><root/>'
        for finding in before.findings
        if finding.code == "empty_xml_part" and finding.partname is not None
    }
    changes = [Change("filled_empty_custom_xml", name) for name in sorted(replacements)]
    return finish(original, before, replacements, changes, [])


def _strip_relationships(
    content: bytes, source_part: str, targets_to_remove: set[str]
) -> bytes | None:
    root = parse_xml(content)
    changed = False
    for rel in list(root.findall(f"{{{REL_NS}}}Relationship")):
        if rel.get("TargetMode") == "External":
            continue
        raw_target = rel.get("Target", "")
        if not raw_target:
            continue
        try:
            resolved = resolve_target(source_part, raw_target)
        except ValueError:
            continue
        if resolved in targets_to_remove:
            root.remove(rel)
            changed = True
    return xml_bytes(root) if changed else None


def _strip_overrides(content: bytes, parts_to_remove: set[str]) -> bytes | None:
    root = parse_xml(content)
    changed = False
    for override in list(root.findall(f"{{{CT_NS}}}Override")):
        partname = unquote(override.get("PartName", "")).lstrip("/")
        if partname in parts_to_remove:
            root.remove(override)
            changed = True
    return xml_bytes(root) if changed else None


def _is_repairable_finding(
    finding: Finding, custom_xml_parts: set[str], existing_parts: set[str]
) -> bool:
    if finding.code in _PART_CONTENT_ERRORS and finding.partname in custom_xml_parts:
        return True
    if (
        finding.code in _RELS_ERRORS
        and finding.partname is not None
        and finding.partname.startswith("customXml/_rels/")
    ):
        return True
    if finding.code == "missing_relationship_target" and finding.target is not None:
        return (
            finding.target in custom_xml_parts
            or finding.target.startswith("customXml/")
            or (finding.partname is not None and finding.partname.startswith("customXml/_rels/"))
        ) and finding.target not in existing_parts
    return False


def _remove_broken_custom_xml(original: bytes, before: PackageInspection) -> TransformationResult:
    if not before.findings:
        return unchanged(original, before)

    custom_xml_parts, _ = _custom_xml_scope(before)
    existing_parts = {part.partname for part in before.inventory.parts}
    errors = tuple(
        finding
        for finding in before.findings
        if not _is_repairable_finding(finding, custom_xml_parts, existing_parts)
    )
    if errors:
        return unchanged(original, before, errors=errors)

    removals: set[str] = set()
    dangling_targets: set[str] = set()
    for finding in before.findings:
        if finding.partname is None:
            continue
        if (finding.code in _PART_CONTENT_ERRORS and finding.partname in custom_xml_parts) or (
            finding.code in _RELS_ERRORS and finding.partname.startswith("customXml/_rels/")
        ):
            removals.add(finding.partname)
        elif finding.code == "missing_relationship_target" and finding.target is not None:
            dangling_targets.add(finding.target)

    # Remove per-part .rels files belonging to removed parts, plus exclusive customXmlProps.
    for partname in list(removals):
        rels_name = _rels_path_for(partname)
        if rels_name in existing_parts:
            removals.add(rels_name)
    for rel in before.inventory.relationships:
        if (
            not rel.external
            and rel.source in removals
            and relationship_kind(rel.relationship_type) == "customXmlProps"
            and rel.target in existing_parts
        ):
            still_referenced = any(
                other.target == rel.target and other.source not in removals and not other.external
                for other in before.inventory.relationships
            )
            if not still_referenced:
                removals.add(rel.target)

    targets_to_strip = removals | dangling_targets
    if not targets_to_strip:
        return unchanged(original, before)

    replacements: dict[str, bytes] = {}
    affected_rels = {
        part.partname
        for part in before.inventory.parts
        if relationship_source(part.partname) is not None and part.partname not in removals
    }
    try:
        with ZipFile(io.BytesIO(original)) as archive:
            for rels_name in sorted(affected_rels):
                source_part = relationship_source(rels_name)
                if source_part is None:
                    continue
                updated = _strip_relationships(
                    archive.read(rels_name), source_part, targets_to_strip
                )
                if updated is not None:
                    replacements[rels_name] = updated
            if "[Content_Types].xml" in existing_parts and removals:
                updated_types = _strip_overrides(archive.read("[Content_Types].xml"), removals)
                if updated_types is not None:
                    replacements["[Content_Types].xml"] = updated_types
    except etree.XMLSyntaxError as exc:
        return unchanged(
            original,
            before,
            errors=(Finding("unparseable_xml_part", message=str(exc)),),
        )

    changes = [Change("removed_broken_custom_xml", name) for name in sorted(targets_to_strip)]
    return finish(original, before, replacements, changes, [], removals=removals)


def repair(
    source: PackageSource,
    *,
    policy: RepairPolicy | None = None,
    empty_custom_xml: bool = False,
) -> TransformationResult:
    """Apply explicit pre-open package repairs according to ``policy``.

    By default no modifications are made. Passing ``empty_custom_xml=True`` is
    deprecated and maps to ``RepairPolicy(custom_xml="fill_empty")``.
    """
    if policy is not None and empty_custom_xml:
        raise ValueError("Specify either policy or empty_custom_xml, not both")
    if empty_custom_xml:
        warnings.warn(
            "empty_custom_xml is deprecated; use policy=RepairPolicy(custom_xml='fill_empty')",
            DeprecationWarning,
            stacklevel=2,
        )
        policy = RepairPolicy(custom_xml="fill_empty")
    if policy is None:
        policy = RepairPolicy()

    original = snapshot(source)
    before = inspect(original)
    if policy.custom_xml == "off":
        return unchanged(original, before)
    if policy.custom_xml == "fill_empty":
        return _fill_empty_custom_xml(original, before)
    if policy.custom_xml == "remove_broken":
        return _remove_broken_custom_xml(original, before)
    raise ValueError(f"Unsupported custom_xml repair mode: {policy.custom_xml!r}")
