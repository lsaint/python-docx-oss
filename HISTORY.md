## Release History

**0.6.0 (2026-12-09)**

- Added `Document.extract_content()` for read-only text and table extraction
  from the main document story under `RevisionView.CURRENT` or
  `RevisionView.ORIGINAL`, returning a frozen `DocumentContent` snapshot with
  `ParagraphContent`, `TableContent`, `RowContent`, and `CellContent`.
- Added `DocumentContent.to_text()` with `TextFormat` supporting `physical` and
  `grid` table layouts, plus `TableContent.grid()` for rectangular merged-cell
  resolution.
- Supported transparent containers (`w:sdt`, `w:customXml`, `w:smartTag`,
  `w:hyperlink`, `w:fldSimple`, `w:dir`/`w:bdo`, `w:ruby` base text), complex
  fields, revision paragraph/row merging, and structured extraction `findings`
  (`skipped_content`, `unbalanced_field`, `unsupported_revision_structure`,
  `table_grid_mismatch`, `orphan_vertical_merge`, `merged_cell_content_hidden`).

**0.5.4 (2026-12-03)**

- Added `RepairPolicy(custom_xml="remove_broken")` to remove malformed or
  empty Custom XML parts during `repair(...)`, validating `custom_xml` mode
  values explicitly.
- Added `hyperlink_normalization_probe()` to detect hyperlink normalization
  candidates without loading the full `Document`, and optimized `XmlFacts`
  dispatch during package inspection.
- Rejected DTD declarations on the inspection fast path.

**0.5.3 (2026-12-01)**

- Added `Document.normalize_hyperlinks()` and `HyperlinkNormalizationReport` to
  apply conservative hyperlink field conversion and adjacent link-run merging
  in place on a loaded `Document` without package serialization round trips.
- Reused existing external hyperlink relationships and normalized related story
  parts (such as headers and footers) alongside the main document body.

**0.5.2 (2026-11-23)**

- Fixed `normalize(..., hyperlink_fields=True)` skipping Word `HYPERLINK` fields
  containing the argument-free `\h` switch. Simple and paragraph-local complex
  fields now convert to `w:hyperlink` with `w:history="false"`, preserving the
  switch's documented behavior and retaining link targets, text, and formatting.
- Supported bookmark-only fields such as `HYPERLINK \l "_Toc123" \h` without
  creating external hyperlink relationships. Duplicate switches and malformed
  arguments remain unchanged and are reported as skipped.

**0.5.1 (2026-11-05)**

- Added transparent physical package normalization to open and read ISO/IEC 29500
  Strict Open XML documents without altering original content, user text, target
  references, or Custom XML parts.
- Mapped Strict DrawingML picture namespaces and normalized conformance markers
  to Transitional on physical package reads.
- Added support for universal measurement and percentage strings (e.g. `231.60pt`,
  `25%`) in table cell widths via `ST_MeasurementOrPercent`.
- Added support for reading paragraph logical indentation (`w:start` and `w:end`)
  with automatic fallback to `w:left` and `w:right`, and cleared conflicting logical
  indents on write.
- Supported logical alignment values (`start` and `end`) in paragraph and table
  alignment enumerations.

**0.5.0 (2026-11-02)**

- Rejected DTDs and entity expansion in XML tree serialization.
- Distinguished complete scans from clean inspection reports.
- Kept complex-field detection within its paragraph, including text boxes.
- Ignored indentation in schema-derived Word and DrawingML structures (fingerprint v3).
- Added a callback to exclude package parts or XML subtrees from fingerprints.
- Added a per-part normalization callback and a reusable XML tree serializer.
- Preserved following text when excluding elements with the XML tree serializer.
- Preserved XML namespace declarations when fingerprinting, including namespace
  references in attribute values.
- Ignored formatting whitespace in known Word structural XML elements by default
  when fingerprinting, preserving text and allowing exact structural whitespace comparison.
- Fixed hyperlink field conversion when proofing markers appear in the result.
- Added streaming story queries with caller-defined predicates and optional early exit.
- Replaced the fixed hyperlink feature fields with general-purpose scan events.

**0.4.0 (2026-10-29)**

- Added explicit, transactional empty Custom XML repair and conservative hyperlink
  field conversion and run merging, with immutable change reports and selection callbacks.
- Added read-only package inspection with immutable inventories, structured findings,
  empty and whitespace-only XML detection, and streaming hyperlink feature detection
  across Word story parts.
- Added configurable SHA-256 package fingerprints with incremental payload processing,
  XML canonicalization, and explicit part, relationship, and XML exclusions.

**0.3.3 (2026-09-10)**

- Switched PyPI distribution to GitHub Actions automated releases using PyPI Trusted Publishing (OIDC).
- Added support for workflow_dispatch triggers targeting TestPyPI and PyPI.
- Streamlined release validation, test gatekeeping, and distribution verification.

**0.3.2 (2026-09-08)**

- Restored the 0.0.12 architecture where OXML elements (`CT_R`, `CT_P`, `CT_Hyperlink`)
  do not override lxml's Cython `_Element.text` descriptor, resolving text duplication
  when calling `itertext()` on bare `lxml.etree._Element` parent nodes (such as revision
  tags `w:ins`, `w:del`, and container tags like `w:txbxContent`).
- Standardized OXML rich-text extraction and assignment on `.texts`, while maintaining full
  compatibility for public proxy APIs (`Paragraph.text`, `Run.text`, `Hyperlink.text`, `_Cell.text`).
- Documented the intentional upstream difference in the compatibility guide.

- Fixed an issue where calling `itertext()` on oxml elements produced duplicated
  text due to overridden `.text` properties.

**0.3.0 (2026-08-29)**

- Added opt-in package-level document sanitization for personal metadata,
  comments, web extensions, and formatting revision history.
- Added structured sanitization reports and real Word comment round-trip coverage.

**0.2.0 (2026-08-24)**

- Added direct loading from raw DOCX bytes with ``Document(bytes)``.
- Added ``Document.to_bytes()`` for in-memory export and ``Document.copy()``
  for independent document snapshots.
- Added safe removal of Custom XML parts, including their document and property
  relationships.
- Added real-document EMF round-trip coverage and corrected the EMF MIME type.
- Documented the capability matrix, upstream maintenance policy, and
  compatibility boundary with official ``python-docx``.

**0.1.1 (2026-08-21)**

- Added Python 3.14 support and CI coverage for Python 3.12 through 3.14.
- Added real Microsoft Word document round-trip coverage for floating pictures,
  SVG images, East Asian fonts, and multiple Custom XML parts.
- Fixed automatic Custom XML part naming to select an available `itemN.xml`
  name and reject explicit name collisions.
- Expanded the project overview, installation guide, in-memory document examples,
  and Custom XML lifecycle documentation.

**0.1.0 (2026-02-02)**

- **UPSTREAM MERGE** with python-docx 1.2.0.
- Backward Compatibility: Fixed a regression where `Font.name` returned a dictionary. It now correctly returns a string (ASCII name) while supporting multi-script assignment via setter. Added `Font.eastAsia` and `Font.hAnsi` properties for fine-grained font control.

**0.0.12 (2025-12-03)**

- default dpi for jpeg #33

**0.0.11 (2025-11-17)**

- round-float viewbox and enhance svg unit parsing #31

**0.0.10 (2025-11-13)**

- Fix modern bool representations in .docx files. #29
- Fix \_dimensions_from_stream doesn't handle units properly from svg. #30

**0.0.9 (2024-11-26)**

- svg file support in add_picture. #27
- update docs.

**0.0.8 (2024-11-22)**

- EastAsia font support fixes. #25
- Update README.md. #26

**0.0.7 (2022-10-29)**

- add emf image file support. #24

**0.0.6 (2022-10-21)**

- change default custom xml file name to item1. #23

**0.0.5 (2022-8-08)**

- minor refactor custom-properties.
- add add_float_picture in Document. #21

**0.0.4 (2022-7-21)**

- public python-docx-oss docs @ readthedocs.
- add delete_item in CustomXmlPart. #17

**0.0.3 (2022-7-01)**

- Change method text to texts in CT_R. #14
- Add external target_ref setter. #15
- Blacken all Python files.

**0.0.2 (2022-06-24)**

- Add custom xml support. #10
- Add Part **eq**.
- Add Part element setter.
- Add Relationships parts_with_reltype.

**0.0.1 (2022-06-16)**

- Only support Python3.8, 3.9 and 3.10.
- Add custom properties support. #2
- Add drop_rels in Package. #5
- Add drop_rels in Part. #5
- Add default NumberingPart. #4
- Fix Python3.8+ **dict** TypeError. #6
- Add some typehint.
