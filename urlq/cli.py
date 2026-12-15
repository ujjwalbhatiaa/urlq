"""Command-line interface for urlq."""

from __future__ import annotations

import argparse
import json
import sys

from .core import (
    URLError,
    check_url,
    clean_url,
    decode_text,
    encode_text,
    get_param,
    normalize_url,
    parse_url,
    remove_params,
    set_params,
)


def _read_lines() -> list[str]:
    return [line.strip() for line in sys.stdin if line.strip()]


def _urls_or_stdin(urls: list[str]) -> list[str]:
    return urls if urls else _read_lines()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="urlq",
        description="Inspect URLs and do query-string surgery from the "
        "command line: parse, get/set/remove parameters, strip tracking "
        "parameters, normalize, check, and percent-encode/decode.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("parse", help="show a URL's components")
    p.add_argument("url")
    p.add_argument("--json", action="store_true", help="emit JSON")
    p.add_argument("--show-password", action="store_true",
                   help="do not mask an embedded password")

    p = sub.add_parser("params", help="list query parameters, one per line")
    p.add_argument("url")
    p.add_argument("--json", action="store_true", help="emit JSON")

    p = sub.add_parser("get", help="print a query parameter's value(s)")
    p.add_argument("url")
    p.add_argument("key")
    p.add_argument("--all", action="store_true",
                   help="print every value (default: first only)")

    p = sub.add_parser("set", help="set query parameters (KEY=VALUE ...)")
    p.add_argument("url")
    p.add_argument("assignments", nargs="+", metavar="KEY=VALUE")

    p = sub.add_parser("remove", help="remove query parameters by key")
    p.add_argument("url")
    p.add_argument("keys", nargs="+", metavar="KEY")

    p = sub.add_parser("clean", help="strip tracking parameters "
                       "(utm_*, fbclid, gclid, ...); URLs or stdin lines")
    p.add_argument("urls", nargs="*", metavar="URL")
    p.add_argument("--sort", action="store_true", help="sort remaining parameters")
    p.add_argument("--no-fragment", action="store_true", help="drop the #fragment")

    p = sub.add_parser("normalize", help="canonical form for comparison; "
                       "URLs or stdin lines")
    p.add_argument("urls", nargs="*", metavar="URL")
    p.add_argument("--no-sort", action="store_true",
                   help="keep query parameter order")

    p = sub.add_parser("check", help="report problems with URLs "
                       "(exit 1 if any); URLs or stdin lines")
    p.add_argument("urls", nargs="*", metavar="URL")

    for name, help_text in (
        ("encode", "percent-encode text"),
        ("decode", "percent-decode text"),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("text", nargs="*", help="text (default: read stdin)")
        p.add_argument("--form", action="store_true",
                       help="form encoding: space is '+'")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return _run(args)
    except URLError as exc:
        print(f"urlq: error: {exc}", file=sys.stderr)
        return 2


def _run(args: argparse.Namespace) -> int:
    command = args.command

    if command == "parse":
        parsed = parse_url(args.url)
        if args.json:
            print(json.dumps(parsed.to_dict(args.show_password), indent=2))
            return 0
        data = parsed.to_dict(args.show_password)
        for label in ("scheme", "username", "password", "host", "port",
                      "path", "query", "fragment"):
            value = data[label]
            print(f"{label + ':':<10} {'' if value is None else value}")
        if parsed.params:
            print("params:")
            for key, value in parsed.params:
                print(f"  {key} = {value}")
        return 0

    if command == "params":
        parsed = parse_url(args.url)
        if args.json:
            print(json.dumps(
                [{"key": k, "value": v} for k, v in parsed.params], indent=2))
        else:
            for key, value in parsed.params:
                print(f"{key}={value}")
        return 0

    if command == "get":
        values = get_param(args.url, args.key)
        if not values:
            print(f"urlq: no parameter {args.key!r}", file=sys.stderr)
            return 1
        for value in values if args.all else values[:1]:
            print(value)
        return 0

    if command == "set":
        assignments = []
        for item in args.assignments:
            if "=" not in item:
                print(f"urlq: error: expected KEY=VALUE, got {item!r}",
                      file=sys.stderr)
                return 2
            key, value = item.split("=", 1)
            assignments.append((key, value))
        print(set_params(args.url, assignments))
        return 0

    if command == "remove":
        print(remove_params(args.url, args.keys))
        return 0

    if command == "clean":
        for url in _urls_or_stdin(args.urls):
            print(clean_url(url, sort=args.sort,
                            drop_fragment=args.no_fragment))
        return 0

    if command == "normalize":
        for url in _urls_or_stdin(args.urls):
            print(normalize_url(url, sort_query=not args.no_sort))
        return 0

    if command == "check":
        status = 0
        for url in _urls_or_stdin(args.urls):
            problems = check_url(url)
            if problems:
                status = 1
                for problem in problems:
                    print(f"{url}: {problem}")
            else:
                print(f"{url}: ok")
        return status

    if command in ("encode", "decode"):
        texts = args.text if args.text else _read_lines()
        func = encode_text if command == "encode" else decode_text
        for text in texts:
            print(func(text, form=args.form))
        return 0

    return 2  # pragma: no cover - argparse enforces the choices


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
