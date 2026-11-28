# WordLoom — Python Implementation

This document covers the internals of the Python library, including the core
data model, the `load()` API, and available opt-in extensions.

---

## Core data model: `language_item`

`language_item` is a `str` subclass.  Every item parsed from a loom file is
one of these.  Converting to `str` gives the default-language text, which
means items drop into any `str.format()` call naturally.

Key attributes:

| Attribute | Type | Description |
|---|---|---|
| `lang` | `str` | Default language code (BCP 47) |
| `altlang` | `dict[str, str]` | Alternate-language texts keyed by language code |
| `meta` | `dict` | Raw metadata from the TOML table (non-reserved keys) |
| `markers` | `list \| None` | Template variable names declared with `_m` |
| `file_bindings` | `dict[str, str]` | Resolved file/dir/glob inclusions (empty when the feature is not active) |
| `legacy_format` | `bool` | `True` only when loaded with the deprecated `legacy-format` feature |

### `in_lang(lang)`

Returns the alternate-language text for `lang`, or `None` if not present.

### Placeholders

`render()` and `template()` fill only **plain placeholders**: `{name}`, where the
name is word characters and `-` (any TOML bare key works, e.g. `{code-snippet}`).
Escaped braces `{{` / `}}` give literal `{` / `}`.

Everything else `str.format` would accept is refused with `ValueError`:

| Placeholder | Why it's refused |
|---|---|
| `{doc.text}`, `{doc.__init__.__globals__[API_KEY]}` | Attribute/index access reads data off passed-in objects, including module globals such as secrets |
| `{name!r}` | Conversions call `repr()`/`ascii()` on the value |
| `{x:>100000000}` | Format specs can force huge allocations (100 MB from 15 characters of template) |
| `{}`, `{0}` | Positional fields; values are passed by name |
| `{https://example.org/svc}` | URL markers are allowed by the spec, but not resolved by this library |

Items that declare `_m` are treated as templates and **checked at `load()` time**,
so a bad placeholder fails when the loom loads, naming the item. URL markers pass
this check. If `_m` and the placeholders in the text differ, `load()` warns.

Items **without** `_m` aren't checked at load, so plain text with literal braces
(e.g. a JSON example in a system prompt used via `str(item)`) loads as before.
They're checked only if you call `render()` or `template()`.

### `render(**kwargs)`

Fills in the template, merging `file_bindings` with any runtime `kwargs`
(runtime values win on collision). Each value is inserted as `format(value, '')`,
which is what `str.format` does for a plain `{name}`, so output is unchanged for
plain placeholders.

```python
prompt.render(extra='value')
# same result as: str(prompt).format(**{**prompt.file_bindings, **kwargs}) for plain placeholders
```

A missing value raises `KeyError`, as with `str.format`.

### `template(**kwargs)`

Returns a [`string.templatelib.Template`](https://docs.python.org/3/library/string.templatelib.html)
(PEP 750) instead of a string. Each placeholder becomes an `Interpolation` whose
`.expression` is the placeholder name and whose `.value` is the raw value,
unconverted. This lets callers process values before joining, e.g. fencing
untrusted or `file:`-included content:

```python
tmpl = loom['summarize'].template(doc=untrusted_text)
prompt = ''.join(p if isinstance(p, str) else f'<doc>\n{p.value}\n</doc>' for p in tmpl)
```

`render()` is `template()` joined with `format(value, '')`.

### `clone(**overrides)`

Returns a new `language_item` with selective attribute overrides.
`file_bindings` is preserved unless explicitly replaced.

---

## `load()` and `loads()` — reading a loom

```python
wordloom.load(fp, lang='en', preserve_key=False, features=None, base_dir=None)   # a file
wordloom.loads(s, lang='en', preserve_key=False, features=None, base_dir=None)   # TOML content
```

Both return a `dict` mapping each TOML key (and its default-language text) to a
`language_item`.  Only items whose `lang` (or the file-level default `lang`)
matches the requested `lang` are included.  As with `tomllib` and `json`,
`load()` is for files and `loads()` is for content in memory.

### Input forms

| Call | Behaviour |
|---|---|
| `load(pathlib.Path)` | Read from disk; parent directory used as loom base |
| `load(str)` naming an existing file | Read from disk; parent directory used as loom base |
| `load(file_object)` | Read directly; `.name` used to detect loom base if it's a real path |
| `loads(str)` or `loads(bytes)` | Parsed as TOML content; never touches the filesystem |
| `load(str)` not naming a file, or `load(bytes)` | **Deprecated:** parsed as content, with `DeprecationWarning`. A future release will treat every `str` as a path |

**Use `loads()` for strings you don't fully control.**  `load()` treats any
string that names an existing file as a path, so content from an untrusted
source could make it read a different file from disk:

```python
wordloom.load(user_supplied)    # reads /srv/app/other_prompts.toml if that's what the string says
wordloom.loads(user_supplied)   # always parses the string itself as TOML
```

### Parameters

`lang` — language to select (default: `'en'`).

`preserve_key` — if `True`, the TOML key name is stored in `meta['_key']`.

`features` — optional extensions to enable: any iterable of names (`set`,
`frozenset`, `list`, …) or a mapping of name → bool, where a truthy value
activates that feature.  Available: `file-inclusion` (below) and
`legacy-format` (deprecated: allows any `str.format` placeholder in templates
and renders with unrestricted `str.format`; emits `DeprecationWarning`).
Example:

```python
loom = wordloom.load(Path('prompts.toml'), features={'file-inclusion'})
# or equivalently:
loom = wordloom.load(Path('prompts.toml'), features={'file-inclusion': True})
```

`base_dir` — override the auto-detected loom base directory.  Useful when
loading from a `bytes` or in-memory string with extensions that need path
resolution.

---

## Extension: `file-inclusion`

**Module**: `wordloom.ext.file_includes`  
**Feature key**: `'file-inclusion'`

This extension interprets metadata values that carry a scheme prefix as
references to external content, and resolves them at load time.

**Warning:** The security model prevents path traversal, but it cannot protect against malicious *content* inside included files. If file contents are user-influenced or come from untrusted sources, they could inject instructions into your prompts. Only include files you trust, or inspect/strip their content before loading.


### TOML syntax

```toml
[my_prompt]
_ = """
Analyse the following documents:

{corpus}
"""
_m = ["corpus"]
corpus = "dir:documents"
```

Any metadata key (non-`_`, non-`lang`) whose string value begins with one of
the three schemes below is treated as a file reference.  All other metadata
values pass through unmodified.

| Scheme | Example value | Resolves to |
|---|---|---|
| `file:<rel-path>` | `file:context/background.txt` | UTF-8 content of that file |
| `dir:<rel-path>` | `dir:analysis` | All UTF-8 files under that directory, concatenated with `=== relative/path ===` headers |
| `glob:<pattern>` | `glob:notes/**/*.md` | All UTF-8 files matching the glob, same concatenation format |

Paths are always **relative to the directory containing the loom TOML file**.

### Accessing resolved content

```python
from pathlib import Path
import wordloom

loom = wordloom.load(Path('prompts.toml'), features={'file-inclusion'})

prompt = loom['my_prompt']

# Inspect what was resolved
print(prompt.file_bindings)  # {'corpus': '=== doc1.txt ===\n...'}

# Format the template — file_bindings are applied automatically
result = prompt.render()

# Supply additional runtime values; they override file_bindings on collision
result = prompt.render(extra_context='additional info')
```

The raw metadata values (`"dir:documents"` etc.) remain in `prompt.meta`
unchanged — `file_bindings` holds only the resolved content.

### Security model

The extension enforces that all resolved paths stay within the loom base
directory:

- Absolute paths (`file:/etc/passwd`) → `ValueError`
- Traversal escapes (`file:../../secret`) → `ValueError`
- `glob:` patterns with `..` segments → `ValueError`
- Missing `file:` target → `FileNotFoundError`
- Missing `dir:` target → `NotADirectoryError`

For `dir:` and `glob:` scans:
- Files larger than 2 MB are silently skipped
- Non-UTF-8 files are silently skipped
- Hidden paths (any component starting with `.`) are silently skipped

### Requiring a base directory

The extension needs to know where the loom file lives.  It is auto-detected
when you `load()` a `Path`, a path string, or an `open()` handle.  With
`loads()`, set `base_dir` explicitly:

```python
loom = wordloom.loads(toml_bytes, features={'file-inclusion'}, base_dir='/path/to/loom-dir')
```

Without a base directory, the feature raises `ValueError` at load time.
