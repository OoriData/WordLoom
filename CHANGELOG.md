# Changelog
<!--
Notable changes to Onya are recorded here. Format based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/). Project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

For interim changes not yet earmarked for a particular release, can use this header at the top:
## [Unreleased]
-->

## [0.10.2] - 20261124: Bump Python version floor to 3.14, plus assorted fixes.

### Changed

- **Minimum Python is now 3.14** (was 3.12)
- Dropped the `tomli` dependency in favor of stdlib `tomllib`; WordLoom now has no runtime dependencies
- `load(features=...)` accepts any mapping or iterable of feature names (e.g. `frozenset`, `list`), not just `set`/`dict`
- Deprecated `text`/`markers` item keys now warn with `DeprecationWarning` (was `UserWarning`)
- `language_item` raises `TypeError` for a non-`str` value (was an `assert`, skipped under `-O`)
- A file handle whose `.name` isn't a real path (e.g. `<stdin>`, fd-opened files) no longer yields a bogus base directory
- `load()` indexes each item under its key and its text with one shared `language_item` object instead of two copies
- CI/publish workflows: least-privilege `permissions`, `persist-credentials: false`, and build split from the trusted-publishing job

### Fixed

- Explicit `file:` inclusions over the 2 MB cap now raise `ValueError`, as documented (previously read in full)
- Windows-style absolute paths in `file:`/`dir:`/`glob:` values are rejected up front
- `language_item` and `clone()` docstring examples now show the actual output
- Removed the `License ::` classifier, which conflicts with the SPDX `license` field (PEP 639)

- `wordloom.load` no longer leaves the file open when given a `Path` or path string (raised a `ResourceWarning` per loom file under Python 3.14)

## [0.10.1] - 20260514

### Added

- WordLoom implementation doc
- WordLoom implementation extensions mechanism
- WordLoom implementation extensions for file/dir/glob inclusions
- Files: implementation.md, CONTRIBUTING.md and this very CHANGELOG.md 😆
- AI coding agent controls & conventions

### Changed

- Packaging cleanup

## [0.10.0] - 20251105

- Initial standalone public release
- Split from [OgbujiPT](https://github.com/OoriData/OgbujiPT)
