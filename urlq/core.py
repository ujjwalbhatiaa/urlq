"""Core URL parsing and query-string surgery for urlq.

Pure standard library. Everything here is a pure function over strings,
so the CLI stays a thin shell and the logic is easy to test.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, quote, quote_plus, unquote, unquote_plus, urlsplit, urlunsplit

# Query keys that exist only to track where a click came from. `clean`
# removes these (plus any utm_* key) and nothing else.
TRACKING_KEYS = frozenset(
    {
        "fbclid", "gclid", "dclid", "gclsrc", "msclkid", "yclid", "twclid",
        "igshid", "mc_cid", "mc_eid", "mkt_tok", "_hsenc", "_hsmi",
        "vero_id", "oly_anon_id", "oly_enc_id", "__s", "rb_clickid",
        "s_cid", "wickedid", "zanpid", "ref_src",
    }
)

DEFAULT_PORTS = {"http": 80, "https": 443, "ws": 80, "wss": 443, "ftp": 21}

# RFC 3986 unreserved characters: percent-encoding them is never needed,
# so normalization decodes them (e.g. %7E -> ~).
_UNRESERVED = frozenset(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"
)
_PCT_RE = re.compile(r"%([0-9A-Fa-f]{2})")
_BAD_PCT_RE = re.compile(r"%(?![0-9A-Fa-f]{2})")


class URLError(ValueError):
    """Raised when a string is not a usable URL."""


@dataclass
class ParsedURL:
    raw: str
    scheme: str
    username: str | None
    password: str | None
    host: str | None
    port: int | None
    path: str
    query: str
    fragment: str
    params: list[tuple[str, str]] = field(default_factory=list)

    @property
    def is_absolute(self) -> bool:
        return bool(self.scheme)

    @property
    def path_segments(self) -> list[str]:
        return [unquote(seg) for seg in self.path.split("/") if seg]

    def to_dict(self, show_password: bool = False) -> dict:
        password = self.password
        if password is not None and not show_password:
            password = "***"
        return {
            "url": self.raw,
            "scheme": self.scheme or None,
            "username": self.username,
            "password": password,
            "host": self.host,
            "port": self.port,
            "path": self.path,
            "path_segments": self.path_segments,
            "query": self.query,
            "params": [{"key": k, "value": v} for k, v in self.params],
            "fragment": self.fragment or None,
            "absolute": self.is_absolute,
        }


def parse_url(url: str) -> ParsedURL:
    """Parse *url*, raising URLError for things urlsplit silently accepts.

    urlsplit is lenient: it defers a bad port until you ask for it and
    never complains about spaces or broken percent-escapes. A CLI that
    claims to check URLs should catch those up front.
    """
    if not url or not url.strip():
        raise URLError("empty URL")
    if url != url.strip() or any(ch.isspace() for ch in url):
        raise URLError(f"URL contains whitespace: {url!r}")
    if _BAD_PCT_RE.search(url):
        raise URLError(f"invalid percent-encoding in URL: {url!r}")
    try:
        parts = urlsplit(url)
    except ValueError as exc:  # e.g. invalid IPv6 literal
        raise URLError(str(exc)) from exc
    try:
        port = parts.port
    except ValueError as exc:
        raise URLError(f"invalid port in URL: {url!r}") from exc
    host = parts.hostname  # lowercased, brackets stripped for IPv6
    after_scheme = url[len(parts.scheme) + 1:] if parts.scheme else url
    if after_scheme.startswith("//") and not host and parts.scheme != "file":
        # e.g. "https:///path" — an authority marker with no host.
        raise URLError(f"missing host in URL: {url!r}")
    return ParsedURL(
        raw=url,
        scheme=parts.scheme.lower(),
        username=unquote(parts.username) if parts.username else None,
        password=unquote(parts.password) if parts.password else None,
        host=host,
        port=port,
        path=parts.path,
        query=parts.query,
        fragment=parts.fragment,
        params=parse_qsl(parts.query, keep_blank_values=True),
    )


def _rebuild(parsed: ParsedURL, *, params=None, fragment=None,
             scheme=None, host=None, port="keep", path=None) -> str:
    scheme = parsed.scheme if scheme is None else scheme
    host = parsed.host if host is None else host
    port = parsed.port if port == "keep" else port
    path = parsed.path if path is None else path
    fragment = parsed.fragment if fragment is None else fragment
    if params is None:
        query = parsed.query
    else:
        # Blank values stay explicit ("?flag=") so a round-trip through
        # parse_qsl(keep_blank_values=True) is lossless.
        query = "&".join(
            f"{quote(k, safe='')}={quote(v, safe='')}" for k, v in params
        )
    netloc = ""
    if host is not None:
        netloc = f"[{host}]" if ":" in host else host
        if port is not None:
            netloc = f"{netloc}:{port}"
        if parsed.username:
            userinfo = quote(parsed.username, safe="")
            if parsed.password:
                userinfo += ":" + quote(parsed.password, safe="")
            netloc = f"{userinfo}@{netloc}"
    elif parsed.raw.startswith("//"):
        netloc = ""
    return urlunsplit((scheme, netloc, path, query, fragment))


def get_param(url: str, key: str) -> list[str]:
    """All values for *key*, in order (empty list if absent)."""
    return [v for k, v in parse_url(url).params if k == key]


def set_params(url: str, assignments: list[tuple[str, str]]) -> str:
    """Set query keys: replace existing values in place, append new keys.

    If a key appears several times, the first occurrence takes the new
    value and the duplicates are dropped — that is what "set" means.
    Order of untouched parameters is preserved.
    """
    parsed = parse_url(url)
    params = list(parsed.params)
    for key, value in assignments:
        if not key:
            raise URLError("empty query key")
        positions = [i for i, (k, _) in enumerate(params) if k == key]
        if positions:
            params[positions[0]] = (key, value)
            for i in reversed(positions[1:]):
                del params[i]
        else:
            params.append((key, value))
    return _rebuild(parsed, params=params)


def remove_params(url: str, keys: list[str]) -> str:
    parsed = parse_url(url)
    drop = set(keys)
    return _rebuild(parsed, params=[p for p in parsed.params if p[0] not in drop])


def is_tracking_key(key: str) -> bool:
    lowered = key.lower()
    return lowered.startswith("utm_") or lowered in TRACKING_KEYS


def clean_url(url: str, *, sort: bool = False, drop_fragment: bool = False) -> str:
    """Strip tracking parameters; optionally sort the rest / drop fragment."""
    parsed = parse_url(url)
    params = [p for p in parsed.params if not is_tracking_key(p[0])]
    if sort:
        params.sort(key=lambda p: (p[0], p[1]))
    return _rebuild(
        parsed, params=params, fragment="" if drop_fragment else None
    )


def _normalize_pct(text: str) -> str:
    """Decode percent-encoded unreserved chars; uppercase the rest."""
    def repl(match: re.Match) -> str:
        char = chr(int(match.group(1), 16))
        return char if char in _UNRESERVED else "%" + match.group(1).upper()
    return _PCT_RE.sub(repl, text)


def _resolve_path(path: str) -> str:
    """Resolve '.' and '..' segments (RFC 3986 remove_dot_segments)."""
    if not path:
        return path
    absolute = path.startswith("/")
    trailing = path.endswith(("/", "/.", "/.."))
    out: list[str] = []
    for segment in path.split("/"):
        if segment in ("", "."):
            continue
        if segment == "..":
            if out:
                out.pop()
            continue
        out.append(segment)
    resolved = ("/" if absolute else "") + "/".join(out)
    if trailing and not resolved.endswith("/"):
        resolved += "/"
    return resolved or ("/" if absolute else "")


def normalize_url(url: str, *, sort_query: bool = True) -> str:
    """Canonical form for comparing two URLs that mean the same thing.

    Lowercases scheme/host, drops a default port, resolves dot
    segments, normalizes percent-escapes, and (by default) sorts the
    query. The fragment is kept: it is part of what the URL points at.
    """
    parsed = parse_url(url)
    port = parsed.port
    if port is not None and DEFAULT_PORTS.get(parsed.scheme) == port:
        port = None
    params = [(_normalize_pct(k), _normalize_pct(v)) for k, v in parsed.params]
    if sort_query:
        params.sort(key=lambda p: (p[0], p[1]))
    return _rebuild(
        parsed,
        params=params,
        port=port,
        path=_normalize_pct(_resolve_path(parsed.path)),
        fragment=_normalize_pct(parsed.fragment),
    )


def encode_text(text: str, *, form: bool = False) -> str:
    """Percent-encode text. form=True encodes spaces as '+' (query style)."""
    return quote_plus(text, safe="") if form else quote(text, safe="")


def decode_text(text: str, *, form: bool = False) -> str:
    if _BAD_PCT_RE.search(text):
        raise URLError(f"invalid percent-encoding: {text!r}")
    return unquote_plus(text) if form else unquote(text)


def check_url(url: str) -> list[str]:
    """Return a list of problems with *url* (empty means it looks fine)."""
    try:
        parsed = parse_url(url)
    except URLError as exc:
        return [str(exc)]
    problems: list[str] = []
    if parsed.scheme and parsed.scheme not in (
        "http", "https", "ws", "wss", "ftp", "file", "mailto", "tel",
    ):
        problems.append(f"unusual scheme: {parsed.scheme}")
    if parsed.scheme in ("http", "https", "ws", "wss", "ftp") and not parsed.host:
        problems.append(f"{parsed.scheme} URL without a host")
    if parsed.host and "." not in parsed.host and parsed.host != "localhost" \
            and ":" not in parsed.host:
        problems.append(f"host has no dot (not a public hostname): {parsed.host}")
    if parsed.password:
        problems.append("URL embeds a password")
    return problems
