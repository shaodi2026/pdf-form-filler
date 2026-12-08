# Changelog

All notable changes to pdf-form-filler are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-09

### Added

- Field definitions (`Field`) with type, required, length, pattern and
  numeric-range rules, plus JSON spec loading with duplicate detection.
- Row validation collecting every problem per row (required, number,
  date, length, whole-value regex).
- Zero-dependency PDF 1.4 writer producing print-ready filled form
  pages: flow layout with wrapping and pagination, plus fixed-position
  fields pinned by `x`/`y` coordinates.
- AcroForm field-name discovery (`extract_field_names`) for PDFs with
  uncompressed objects, to bootstrap a field spec from a template.
- Batch driver over CSV/JSON data tables: one PDF per valid row,
  template-based naming (`{name}_{date}.pdf`) with filesystem
  sanitisation and `-2`, `-3` conflict avoidance.
- Batch report with success/failure counts, per-row failure reasons,
  the output file manifest and WinAnsi replacement warnings.
- Command line interface (`python -m pdf_form_filler`) including a
  `--scan` mode for field-name discovery.
- Test suite including randomised cross-checks against an independent
  brute-force reference for validation and naming.
