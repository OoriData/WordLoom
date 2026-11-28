# Changelog
<!--
Notable changes to WordLoom (the reference Python implementation of Word Loom) are recorded here. Format based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).
Project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

For interim changes not yet earmarked for a particular release, can use this header at the top:
## [Unreleased]
-->

## [0.11.0] - 20261128: Bump Python version floor to 3.14, plus assorted fixes. Safe template rendering: restrict placeholders, and return a `string.templatelib.Template`. New, unambiguous `wordloom.loads()`.

### Added

- `language_item.template(**kwargs)` returns a `string.templatelib.Template` (PEP 750), so callers can escape or fence values before joining (#3)
- `loads(s)` parses TOML content (`str` or `bytes`) and never reads from the filesystem; use it for strings you don't fully control (#3)
- `legacy-format` feature (deprecated) to keep unrestricted `str.format` placeholders for one release (#3)

### Changed

- **Minimum Python is now 3.14** (was 3.12)
- Dropped the `tomli` dependency in favor of stdlib `tomllib`; WordLoom now has no runtime dependencies
- `load(features=...)` accepts any mapping or iterable of feature names (e.g. `frozenset`, `list`), not just `set`/`dict`
- Deprecated `text`/`markers` item keys now warn with `DeprecationWarning` (was `UserWarning`)
- `language_item` raises `TypeError` for a non-`str` value (was an `assert`, skipped under `-O`)
- A file handle whose `.name` isn't a real path (e.g. `<stdin>`, fd-opened files) no longer yields a bogus base directory
- `load()` indexes each item under its key and its text with one shared `language_item` object instead of two copies
- CI/publish workflows: least-privilege `permissions`, `persist-credentials: false`, and build split from the trusted-publishing job
- **`render()` fills only plain `{name}` placeholders.** Attribute/index access (`{a.b}`, `{a[0]}`), conversions (`{a!r}`), format specs (`{a:>9}`) and positional fields now raise `ValueError`. Use `features={'legacy-format'}` to keep the old behavior for now (#3)
- Items declaring `_m` are checked at `load()` time: a disallowed placeholder or malformed braces raise `ValueError` naming the item, and an `_m` list that doesn't match the placeholders warns (#3)
- `load(features=...)` raises `TypeError` for a bare string or other non-collection

### Deprecated

- Passing TOML content to `load()` (a `str` that isn't an existing file, or `bytes`). Use `loads()`. A future release will treat every `str` passed to `load()` as a path (#3)

### Fixed

- Explicit `file:` inclusions over the 2 MB cap now raise `ValueError`, as documented (previously read in full)
- Windows-style absolute paths in `file:`/`dir:`/`glob:` values are rejected up front
- `language_item` and `clone()` docstring examples now show the actual output
- Removed the `License ::` classifier, which conflicts with the SPDX `license` field (PEP 639)

- `wordloom.load` no longer leaves the file open when given a `Path` or path string (raised a `ResourceWarning` per loom file under Python 3.14)

### Security

- `load()` reads any string naming an existing file from disk, so untrusted content could redirect it to another file. Use `loads()` for content (#3)
- Templates can no longer read attributes or module globals of objects passed to `render()` (e.g. `{doc.__init__.__globals__[API_KEY]}`), or force huge allocations with format-spec widths (#3)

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
