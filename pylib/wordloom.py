# SPDX-FileCopyrightText: 2023-present Oori Data <info@oori.dev>
# SPDX-License-Identifier: Apache-2.0
# wordloom

'''
Routines to help with processing text in the word loom convention:
https://github.com/OoriData/WordLoom

Word Loom is a TOML-based format for managing language text and templates
for AI/LLM applications, with support for multiple languages and metadata.
'''

import re
import string
import tomllib
import warnings
from collections.abc import Iterable, Mapping
from functools import lru_cache
from pathlib import Path
from string.templatelib import Interpolation, Template

# --- placeholder parsing -------------------------------------------------------------------------
# Only plain names are rendered: word chars plus '-' (TOML bare keys), not all digits (positional).
# Anything else str.format would honor ({a.b}, {a[0]}, {a!r}, {a:>9}) is refused: those let a template
# author read attributes/globals of passed-in objects, or force huge allocations via width specs.
_PLAIN_NAME = re.compile(r'[\w-]+')
# The spec also allows a full URL as a marker, e.g. {https://example.org/svc}. Such items load fine,
# but render()/template() don't resolve URL markers.
_URL_MARKER = re.compile(r'[A-Za-z][A-Za-z0-9+.-]*://\S+')
_FORMATTER = string.Formatter()


@lru_cache(maxsize=1024)
def _parse(text: str) -> tuple[tuple[str, str | None, str | None], ...]:
    '''
    Split template text into (literal, name, other) triples using str.format's own parser.

    name is a plain placeholder name; other is the source text of any other placeholder
    (e.g. '{doc.text}', '{https://example.org}'); both None for a trailing literal.
    Escaped braces ({{ and }}) come back as single literal braces.
    Raises ValueError for malformed braces, e.g. a lone '}'.
    '''
    out = []
    for literal, field, spec, conv in _FORMATTER.parse(text):
        if field is None:
            out.append((literal, None, None))
        elif _PLAIN_NAME.fullmatch(field) and not field.isdigit() and not spec and conv is None:
            out.append((literal, field, None))
        else:
            source = '{' + field + (f'!{conv}' if conv else '') + (f':{spec}' if spec else '') + '}'
            out.append((literal, None, source))
    return tuple(out)


def _is_url_marker(source: str) -> bool:
    return bool(_URL_MARKER.fullmatch(source[1:-1]))


def _check_template(key, text: str, markers, legacy: bool) -> None:
    '''Load-time checks for an item that declares _m (i.e. a template). Raises or warns.'''
    try:
        parts = _parse(text)
    except ValueError as e:
        raise ValueError(f'Item {key!r}: malformed template braces: {e}') from e
    bad = [other for _, _, other in parts if other and not _is_url_marker(other)]
    if bad:
        if not legacy:
            raise ValueError(
                f'Item {key!r}: placeholder(s) {", ".join(bad)} not allowed. Use plain names like {{name}}, '
                "or load with features={'legacy-format'} (deprecated) to keep full str.format behavior")
        warnings.warn(f'Item {key!r}: placeholder(s) {", ".join(bad)} rely on legacy str.format behavior, '
                      'which will be removed', DeprecationWarning, stacklevel=4)
        return
    if isinstance(markers, list):  # _m is documentation; flag drift between it and the text
        found = {name or other[1:-1] for _, name, other in parts if name or other}
        if set(markers) != found:
            warnings.warn(f'Item {key!r}: _m {sorted(markers)} does not match placeholders {sorted(found)}',
                          stacklevel=4)


def _feature_flags(features) -> set[str]:
    '''Normalize features: a mapping of flag → bool, or any iterable of flag names.'''
    if features is None:
        return set()
    if isinstance(features, Mapping):
        return {k for k, v in features.items() if v}
    if isinstance(features, Iterable) and not isinstance(features, str):
        return set(features)
    raise TypeError(f'features must be a mapping or an iterable of names, not {type(features).__name__}')


class language_item(str):
    '''
    Text or template for use with LLM tools
    Largely keeps metadata around language, template markers, etc.

    >>> from wordloom import language_item as LI
    >>> t = LI('spam', deflang='en')
    >>> t
    T('spam')
    >>> t.lang
    'en'
    >>> t = LI('spam', deflang='en', altlang={'fr': 'jambon'})
    >>> t.altlang['fr']
    'jambon'
    '''

    def __new__(cls, value, deflang, altlang=None, meta=None, markers=None, file_bindings=None,
                legacy_format=False):
        '''
        Construct a new text item

        value - text value in the default language
        deflang - default language - made mandatory to avoid sloppy language assumptions
        altlang - dictionary of text values in alternative languages
        meta - dictionary of metadata
        markers - used to specify values that can be set, with the text value is treated as a template
        file_bindings - resolved file/dir/glob inclusions (populated by the file-inclusion feature)
        legacy_format - if True, render() uses unrestricted str.format (deprecated; see render())
        '''
        if not isinstance(value, str):  # explicit check; asserts vanish under -O
            raise TypeError(f'language_item value must be str, not {type(value).__name__}')
        self = super().__new__(cls, value)
        self.lang = deflang  # Default language
        self.meta = meta or {}
        self.markers = markers or {}
        self.altlang = altlang or {}
        self.file_bindings = file_bindings or {}
        self.legacy_format = legacy_format
        return self

    def __repr__(self):
        return f'T({str(self)!r})'

    def in_lang(self, lang):
        return self.altlang.get(lang)

    def template(self, **kwargs) -> Template:
        '''
        Build a string.templatelib.Template (PEP 750) from this item, without rendering it.

        Values come from file_bindings, overridden by kwargs. Each placeholder becomes an
        Interpolation whose .expression is the placeholder name and whose .value is left
        unconverted, so callers can escape or fence values before joining.

        Only plain placeholders ({name}) are supported; anything else raises ValueError.
        A missing value raises KeyError, as str.format does.

        >>> from wordloom import language_item as LI
        >>> tmpl = LI('Hello {name}!', deflang='en').template(name='World')
        >>> tmpl.strings, [(i.expression, i.value) for i in tmpl.interpolations]
        (('Hello ', '!'), [('name', 'World')])
        '''
        values = {**self.file_bindings, **kwargs}
        parts: list[str | Interpolation] = []
        for literal, name, other in _parse(str(self)):
            if other:
                kind = 'URL markers are not resolved' if _is_url_marker(other) else 'only plain {name} is allowed'
                raise ValueError(f'Unsupported placeholder {other} ({kind})')
            parts.append(literal)
            if name is not None:
                parts.append(Interpolation(values[name], name))
        return Template(*parts)

    def render(self, **kwargs) -> str:
        '''
        Fill in this template, merging file_bindings with any runtime kwargs.

        file_bindings values are the base; kwargs override them, so callers can
        supply or override individual slots at runtime. Values are inserted as format(value, '').
        Items flagged legacy_format use unrestricted str.format instead (deprecated).

        >>> from wordloom import language_item as LI
        >>> t = LI('Hello {name}', deflang='en')
        >>> t.render(name='World')
        'Hello World'
        '''
        if self.legacy_format:
            return str(self).format(**{**self.file_bindings, **kwargs})
        return ''.join(p if isinstance(p, str) else format(p.value, '') for p in self.template(**kwargs))

    def clone(self, value=None, deflang=None, altlang=None, meta=None, markers=None, file_bindings=None,
              legacy_format=None):
        '''
        Clone the text item, with optional overrides

        >>> from wordloom import language_item as LI
        >>> t = LI('spam', deflang='en', meta={'tag': 'food'})
        >>> t, t.meta
        (T('spam'), {'tag': 'food'})
        >>> t_cloned = t.clone(meta={'tag': 'protein'})
        >>> t_cloned, t_cloned.meta
        (T('spam'), {'tag': 'protein'})
        >>> t_cloned = t.clone('eggs')
        >>> t_cloned, t_cloned.meta
        (T('eggs'), {'tag': 'food'})
        '''
        value = str(self) if value is None else value
        deflang = self.lang if deflang is None else deflang
        altlang = self.altlang if altlang is None else altlang
        meta = self.meta if meta is None else meta
        markers = self.markers if markers is None else markers
        file_bindings = self.file_bindings if file_bindings is None else file_bindings
        legacy_format = self.legacy_format if legacy_format is None else legacy_format
        return language_item(value, deflang, altlang=altlang, meta=meta, markers=markers, file_bindings=file_bindings,
                             legacy_format=legacy_format)


# Following 2 lines are deprecated
T = language_item
text_item = language_item

LI = language_item  # Alias for language_item


_FEATURES_DOC = '''
    lang       - select only items whose language matches (default: 'en')
    preserve_key - if True, store the TOML key in each item's metadata as '_key'
    features   - optional features to enable: an iterable of names, e.g. ``{'file-inclusion'}``,
                 or a mapping of name → bool, e.g. ``{'file-inclusion': True}``
    base_dir   - explicit base directory for resolving relative paths used by extensions;
                 overrides any value auto-detected from a file path

    Supported features
    ------------------
    ``'file-inclusion'``
        Metadata values with a ``file:``, ``dir:``, or ``glob:`` prefix are resolved
        to their text contents and exposed as ``language_item.file_bindings``.
        Requires a resolvable base directory (load() from a Path/path-string or open() handle,
        or set ``base_dir`` explicitly).
    ``'legacy-format'`` (deprecated)
        Allow placeholders beyond plain ``{name}`` (``{a.b}``, ``{a[0]}``, ``{a!r}``, ``{a:>9}``)
        in templates, and render with unrestricted ``str.format``. Emits ``DeprecationWarning``.

    Template checks
    ---------------
    Items that declare ``_m`` are templates, and are checked at load: any placeholder other
    than a plain name or a URL marker raises ``ValueError`` (unless ``'legacy-format'``), and
    a mismatch between ``_m`` and the placeholders found warns. Items without ``_m`` are only
    checked if rendered, so plain text with literal braces (e.g. JSON examples) loads as before.
'''


# XXX Defaulting to en leaves a bit too imperialist a flavor, really
def load(fp, lang='en', preserve_key=False, features=None, base_dir=None):
    '''
    Read a word loom file and return its items as a mapping (by key and by default-language text).

    fp         - pathlib.Path or path string → read from disk (base dir auto-detected), or
                 a binary file-like object → read directly (.name used for base dir if it's a real path).
                 To parse TOML content held in memory, use loads().
                 Deprecated: a str that isn't an existing file, or bytes, is parsed as TOML content
                 with a DeprecationWarning. A future release will treat every str as a path.

    Example:
    >>> import wordloom
    >>> from pathlib import Path
    >>> loom = wordloom.load(Path('prompts.toml'), features={'file-inclusion'})
    >>> prompt = loom['my_prompt']
    >>> formatted = prompt.render(extra_var='value')
    '''
    detected_base: Path | None = None
    match fp:
        case Path():
            detected_base = fp.parent.resolve()
            data = fp.read_bytes()  # read & close now; no handle left open
        case str() if Path(fp).is_file():
            detected_base = Path(fp).parent.resolve()
            data = Path(fp).read_bytes()
        case str() | bytes():
            # Ambiguous: a str that merely names a file would be read from disk. Steer callers to loads()
            what = 'a str that is not an existing file' if isinstance(fp, str) else 'bytes'
            warnings.warn(f'Passing {what} to load() is deprecated; use loads() to parse TOML content',
                          DeprecationWarning, stacklevel=2)
            return loads(fp, lang=lang, preserve_key=preserve_key, features=features, base_dir=base_dir)
        case _:
            if isinstance(name := getattr(fp, 'name', None), str) and not name.startswith('<'):
                # Real file handle (not e.g. an fd-opened file with int name, or '<stdin>')
                detected_base = Path(name).parent.resolve()
            data = fp.read()
    if base_dir is not None:
        detected_base = Path(base_dir).resolve()
    return _build(tomllib.loads(_decode(data)), lang, preserve_key, features, detected_base)


def loads(s, lang='en', preserve_key=False, features=None, base_dir=None):
    '''
    Parse a word loom from TOML content (str, or UTF-8 bytes) and return its items as a mapping.

    Never reads s from the filesystem, so it's safe for strings from untrusted sources.
    The file-inclusion feature needs base_dir, since there's no file to take it from.

    Example:
    >>> import wordloom
    >>> loom = wordloom.loads("lang = 'en'\\n[hi]\\n_ = 'Hello {name}'\\n_m = ['name']\\n")
    >>> loom['hi'].render(name='World')
    'Hello World'
    '''
    if not isinstance(s, (str, bytes)):
        raise TypeError(f'loads() takes str or bytes TOML content, not {type(s).__name__}; use load() for files')
    loom_base = Path(base_dir).resolve() if base_dir is not None else None
    return _build(tomllib.loads(_decode(s)), lang, preserve_key, features, loom_base)


# Shared parameter docs, kept in one place
load.__doc__ += _FEATURES_DOC
loads.__doc__ += _FEATURES_DOC


def _decode(data) -> str:
    return data.decode('utf-8') if isinstance(data, bytes) else data


def _build(loom_raw: dict, lang, preserve_key, features, loom_base: Path | None) -> dict:
    '''Turn parsed TOML into the item mapping. Shared by load() and loads().'''
    flags = _feature_flags(features)
    file_inclusion = 'file-inclusion' in flags
    legacy = 'legacy-format' in flags

    if file_inclusion and loom_base is None:
        raise ValueError(
            "The 'file-inclusion' feature requires a resolvable loom base directory. "
            'Use load() with a Path, an existing file path string, or an open() file handle, '
            'or set base_dir= explicitly.'
        )

    if file_inclusion:
        from wordloom.ext.file_includes import resolve_file_bindings  # noqa: PLC0415

    # Select text by language
    # FIXME: Only top level, for now. Presumably we'll want to support scoping
    texts = {}
    default_lang = loom_raw.get('lang', None)
    for k, v in loom_raw.items():
        if not isinstance(v, dict):
            # Skip top-level items
            continue
        if 'text' in v:
            warnings.warn('Deprecated attribute "text". Use "_" instead', DeprecationWarning, stacklevel=3)
            text = v['text']
        else:
            text = v.get('_')
        if text is None:  # Skip items without text
            continue
        if 'markers' in v:
            warnings.warn('Deprecated attribute "markers". Use "_m" instead', DeprecationWarning, stacklevel=3)
            markers = v['markers']
        else:
            markers = v.get('_m')
        if v.get('lang') == lang or ('lang' not in v and lang == default_lang):
            altlang = {kk.lstrip('_'): vv for kk, vv in v.items() if (kk.startswith('_') and kk not in ('_', '_m'))}
            meta = {kk: vv for kk, vv in v.items() if (not kk.startswith('_') and kk not in ('text', 'markers'))}
            if preserve_key:
                meta['_key'] = k
            if markers is not None:  # declared template: validate placeholders now
                _check_template(k, text, markers, legacy)
            fb = resolve_file_bindings(v, loom_base) if file_inclusion else {}
            item = language_item(text, lang, altlang=altlang, meta=meta, markers=markers, file_bindings=fb,
                                 legacy_format=legacy)
            if k in texts:
                warnings.warn(f'Key {k} duplicates an existing item, which will be overwritten', stacklevel=3)
            texts[k] = item
            # Also index by literal text (same object; the two entries already shared meta/altlang dicts)
            if text in texts:
                warnings.warn(f'Item default language text {text[:20]!r} duplicates an existing item, '
                              'which will be overwritten', stacklevel=3)
            texts[text] = item
    return texts
