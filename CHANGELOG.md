# Changelog

Notable changes to  Format based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/). Project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.10.2] - 20261123

### Fixed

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
