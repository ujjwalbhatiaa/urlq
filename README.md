# urlq — URL and query-string CLI

Inspect URLs and do query-string surgery from the command line: parse a
URL into its components, get/set/remove query parameters, strip the
tracking parameters that pile up when links are shared, normalize URLs
so equivalent ones compare equal, sanity-check them, and percent-encode
or decode text. Pure Python standard library — no dependencies.

## Install

```bash
pip install .
# or run without installing:
python3 -m urlq --help
```

Requires Python 3.10+.

## Usage

```bash
urlq parse 'https://shop.example.com/items/42?color=blue#reviews'
urlq parse 'https://shop.example.com/items/42?color=blue' --json
urlq params 'https://example.com/search?q=python&page=2'
urlq get 'https://example.com/search?q=python&page=2' q     # python
urlq get 'https://example.com/?a=1&a=2' a --all             # 1, then 2
urlq set 'https://example.com/search?q=python' page=2 sort=new
urlq remove 'https://example.com/?a=1&b=2' b
urlq clean 'https://shop.example.com/i/42?utm_source=news&color=blue'
# https://shop.example.com/i/42?color=blue
urlq normalize 'HTTPS://EXAMPLE.com:443/a/b/../c?b=2&a=1'
# https://example.com/a/c?a=1&b=2
urlq check https://example.com/ https://intranet/           # exit 1
urlq encode 'hello world & friends?'
urlq decode 'hello%20world'
```

`clean`, `normalize`, and `check` also read URLs from stdin, one per
line, so they compose with other tools:

```bash
cat examples/urls.txt | urlq clean --sort --no-fragment
git log --format=%b | grep -o 'https://[^ ]*' | urlq check
```

### What each command does

| Command     | Behaviour                                                                 |
|-------------|---------------------------------------------------------------------------|
| `parse`     | scheme, userinfo, host, port, path, query, fragment, params (`--json` too). An embedded password is masked as `***` unless `--show-password` is given. |
| `params`    | query parameters in order, duplicates and blank values kept (`--json` too) |
| `get`       | first value for a key, or every value with `--all`; exit 1 if absent      |
| `set`       | replace a key in place (duplicates collapse), append new keys, values are percent-encoded for you |
| `remove`    | drop keys; removing the last parameter drops the `?` too                  |
| `clean`     | remove tracking parameters (`utm_*`, `fbclid`, `gclid`, `msclkid`, `mc_cid`, …) and nothing else; `--sort`, `--no-fragment` |
| `normalize` | lowercase scheme/host, drop a default port, resolve `.`/`..` path segments, normalize percent-escapes (`%7e` → `~`, `%2f` → `%2F`), sort the query (`--no-sort` to keep order) |
| `check`     | report problems (bad port, broken percent-encoding, whitespace, missing host, embedded password, dot-less host); exit 1 if any URL has a problem |
| `encode` / `decode` | percent-encode/decode text; `--form` uses `+` for spaces, as in form submissions |

Invalid URLs (whitespace, a non-numeric port, broken `%` escapes, an
authority with no host) are rejected with exit code 2 instead of being
silently mangled — `urllib.parse` alone accepts most of those.

## Library use

```python
from urlq import clean_url, get_param, normalize_url, set_params

clean_url("https://example.com/p?utm_source=x&a=1")   # 'https://example.com/p?a=1'
get_param("https://example.com/?a=1&a=2", "a")        # ['1', '2']
normalize_url("HTTPS://EXAMPLE.com:443/a/../b?b=2&a=1")
set_params("https://example.com/search", [("q", "a b")])
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).

Author: Ujjwal Bhatia
