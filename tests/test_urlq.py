"""Tests for urlq. Run: python3 -m unittest discover -s tests -v"""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout

from urlq import (
    URLError,
    check_url,
    clean_url,
    decode_text,
    encode_text,
    get_param,
    is_tracking_key,
    normalize_url,
    parse_url,
    remove_params,
    set_params,
)
from urlq.cli import main

SHOP = "https://shop.example.com/items/42?utm_source=news&color=blue&size=L#reviews"


def run_cli(argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    old_stdin = None
    if stdin:
        import sys
        old_stdin, sys.stdin = sys.stdin, io.StringIO(stdin)
    try:
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
    finally:
        if old_stdin is not None:
            import sys
            sys.stdin = old_stdin
    return code, out.getvalue(), err.getvalue()


class ParseTests(unittest.TestCase):
    def test_components(self):
        parsed = parse_url(SHOP)
        self.assertEqual(parsed.scheme, "https")
        self.assertEqual(parsed.host, "shop.example.com")
        self.assertIsNone(parsed.port)
        self.assertEqual(parsed.path, "/items/42")
        self.assertEqual(parsed.path_segments, ["items", "42"])
        self.assertEqual(parsed.fragment, "reviews")
        self.assertTrue(parsed.is_absolute)

    def test_params_keep_order_duplicates_and_blanks(self):
        parsed = parse_url("https://example.com/?a=1&a=2&flag=&b=x+y")
        self.assertEqual(
            parsed.params,
            [("a", "1"), ("a", "2"), ("flag", ""), ("b", "x y")],
        )

    def test_userinfo_port_and_ipv6(self):
        parsed = parse_url("http://alice:example-password@[::1]:8080/p")
        self.assertEqual(parsed.username, "alice")
        self.assertEqual(parsed.host, "::1")
        self.assertEqual(parsed.port, 8080)

    def test_password_masked_by_default(self):
        parsed = parse_url("http://alice:example-password@example.com/")
        self.assertEqual(parsed.to_dict()["password"], "***")
        self.assertEqual(parsed.to_dict(show_password=True)["password"], "example-password")

    def test_relative_url(self):
        parsed = parse_url("/search?q=python&page=2")
        self.assertFalse(parsed.is_absolute)
        self.assertEqual(parsed.params, [("q", "python"), ("page", "2")])

    def test_rejects_whitespace_and_empty(self):
        for bad in ("", "  ", "https://example.com/a b"):
            with self.assertRaises(URLError):
                parse_url(bad)

    def test_rejects_bad_percent_encoding(self):
        with self.assertRaises(URLError):
            parse_url("https://example.com/%zz")

    def test_rejects_bad_port_and_missing_host(self):
        with self.assertRaises(URLError):
            parse_url("https://example.com:notaport/")
        with self.assertRaises(URLError):
            parse_url("https:///path")


class ParamSurgeryTests(unittest.TestCase):
    def test_get(self):
        self.assertEqual(get_param(SHOP, "color"), ["blue"])
        self.assertEqual(get_param(SHOP, "missing"), [])
        self.assertEqual(
            get_param("https://example.com/?a=1&a=2", "a"), ["1", "2"])

    def test_set_replaces_in_place_and_appends(self):
        self.assertEqual(
            set_params(SHOP, [("color", "red"), ("page", "2")]),
            "https://shop.example.com/items/42"
            "?utm_source=news&color=red&size=L&page=2#reviews",
        )

    def test_set_collapses_duplicates(self):
        self.assertEqual(
            set_params("https://example.com/?a=1&a=2&b=3", [("a", "9")]),
            "https://example.com/?a=9&b=3",
        )

    def test_set_encodes_values(self):
        self.assertEqual(
            set_params("https://example.com/search", [("q", "a b&c")]),
            "https://example.com/search?q=a%20b%26c",
        )

    def test_set_empty_key_rejected(self):
        with self.assertRaises(URLError):
            set_params("https://example.com/", [("", "x")])

    def test_remove(self):
        self.assertEqual(
            remove_params(SHOP, ["utm_source", "size"]),
            "https://shop.example.com/items/42?color=blue#reviews",
        )

    def test_remove_everything_drops_question_mark(self):
        self.assertEqual(
            remove_params("https://example.com/p?a=1", ["a"]),
            "https://example.com/p",
        )

    def test_ipv6_round_trip(self):
        self.assertEqual(
            set_params("http://[::1]:8080/p", [("a", "1")]),
            "http://[::1]:8080/p?a=1",
        )


class CleanTests(unittest.TestCase):
    def test_strips_tracking_keeps_real_params(self):
        self.assertEqual(
            clean_url(SHOP),
            "https://shop.example.com/items/42?color=blue&size=L#reviews",
        )

    def test_tracking_key_detection(self):
        for key in ("utm_campaign", "UTM_SOURCE", "fbclid", "gclid", "mc_eid"):
            self.assertTrue(is_tracking_key(key), key)
        for key in ("page", "q", "utm", "ref"):
            self.assertFalse(is_tracking_key(key), key)

    def test_clean_sort_and_drop_fragment(self):
        self.assertEqual(
            clean_url("https://example.com/?b=2&utm_x=1&a=1#top",
                      sort=True, drop_fragment=True),
            "https://example.com/?a=1&b=2",
        )


class NormalizeTests(unittest.TestCase):
    def test_case_default_port_dot_segments_and_query_sort(self):
        self.assertEqual(
            normalize_url("HTTPS://EXAMPLE.com:443/a/b/../c/./d?b=2&a=1"),
            "https://example.com/a/c/d?a=1&b=2",
        )

    def test_non_default_port_kept(self):
        self.assertEqual(
            normalize_url("http://example.com:8080/"),
            "http://example.com:8080/",
        )

    def test_percent_normalization(self):
        # %7E is '~' (unreserved, decoded); %2f stays encoded, uppercased.
        self.assertEqual(
            normalize_url("https://example.com/%7Eteam/a%2fb"),
            "https://example.com/~team/a%2Fb",
        )

    def test_equivalent_urls_normalize_equal(self):
        self.assertEqual(
            normalize_url("https://EXAMPLE.com:443/p?b=2&a=1"),
            normalize_url("https://example.com/p?a=1&b=2"),
        )

    def test_no_sort_keeps_order(self):
        self.assertEqual(
            normalize_url("https://example.com/?b=2&a=1", sort_query=False),
            "https://example.com/?b=2&a=1",
        )

    def test_trailing_slash_preserved(self):
        self.assertEqual(
            normalize_url("https://example.com/a/b/"),
            "https://example.com/a/b/",
        )


class EncodeCheckTests(unittest.TestCase):
    def test_encode_decode_round_trip(self):
        text = "hello world & friends?"
        self.assertEqual(encode_text(text), "hello%20world%20%26%20friends%3F")
        self.assertEqual(decode_text(encode_text(text)), text)

    def test_form_encoding(self):
        self.assertEqual(encode_text("a b", form=True), "a+b")
        self.assertEqual(decode_text("a+b", form=True), "a b")
        self.assertEqual(decode_text("a+b"), "a+b")

    def test_decode_rejects_bad_percent(self):
        with self.assertRaises(URLError):
            decode_text("%zz")

    def test_check_ok_and_problems(self):
        self.assertEqual(check_url("https://example.com/p?a=1"), [])
        self.assertTrue(check_url("https://example.com:notaport/"))
        self.assertTrue(any("password" in p for p in
                            check_url("http://alice:example-password@example.com/")))
        self.assertTrue(any("no dot" in p for p in
                            check_url("https://intranet/p")))
        self.assertEqual(check_url("https://localhost:8000/p"), [])


class CliTests(unittest.TestCase):
    def test_parse_json(self):
        code, out, _ = run_cli(["parse", SHOP, "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["host"], "shop.example.com")
        self.assertEqual(data["params"][1], {"key": "color", "value": "blue"})

    def test_params_and_get(self):
        code, out, _ = run_cli(["params", SHOP])
        self.assertEqual((code, out.splitlines()[1]), (0, "color=blue"))
        code, out, _ = run_cli(["get", SHOP, "size"])
        self.assertEqual((code, out.strip()), (0, "L"))

    def test_get_missing_exits_1(self):
        code, _, err = run_cli(["get", SHOP, "nope"])
        self.assertEqual(code, 1)
        self.assertIn("nope", err)

    def test_get_all(self):
        code, out, _ = run_cli(
            ["get", "https://example.com/?a=1&a=2", "a", "--all"])
        self.assertEqual((code, out.splitlines()), (0, ["1", "2"]))

    def test_set_remove_clean_normalize(self):
        code, out, _ = run_cli(["set", SHOP, "page=2"])
        self.assertEqual(code, 0)
        self.assertTrue(out.strip().endswith("size=L&page=2#reviews"))
        code, out, _ = run_cli(["remove", SHOP, "utm_source"])
        self.assertNotIn("utm_", out)
        code, out, _ = run_cli(["clean", SHOP, "--no-fragment"])
        self.assertEqual(
            out.strip(), "https://shop.example.com/items/42?color=blue&size=L")
        code, out, _ = run_cli(
            ["normalize", "HTTPS://EXAMPLE.com:443/a/../b?b=2&a=1"])
        self.assertEqual(out.strip(), "https://example.com/b?a=1&b=2")

    def test_set_bad_assignment_exits_2(self):
        code, _, _ = run_cli(["set", SHOP, "page"])
        self.assertEqual(code, 2)

    def test_clean_and_check_from_stdin(self):
        stdin = SHOP + "\nhttps://example.com/?gclid=x&a=1\n"
        code, out, _ = run_cli(["clean"], stdin=stdin)
        self.assertEqual(code, 0)
        self.assertEqual(len(out.splitlines()), 2)
        self.assertNotIn("gclid", out)
        code, out, _ = run_cli(
            ["check"], stdin="https://example.com/\nhttps://intranet/\n")
        self.assertEqual(code, 1)
        self.assertIn("ok", out)

    def test_encode_decode_cli(self):
        code, out, _ = run_cli(["encode", "a b&c"])
        self.assertEqual((code, out.strip()), (0, "a%20b%26c"))
        code, out, _ = run_cli(["decode", "a%20b%26c"])
        self.assertEqual(out.strip(), "a b&c")

    def test_invalid_url_exits_2(self):
        code, _, err = run_cli(["parse", "https://example.com/%zz"])
        self.assertEqual(code, 2)
        self.assertIn("error", err)


if __name__ == "__main__":
    unittest.main()
