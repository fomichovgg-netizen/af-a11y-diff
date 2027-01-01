import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from a11y_diff import InputError, canonical_url, compare, parse_report, read_report

ROOT = Path(__file__).resolve().parents[1]
PAGE = "https://example.test/"


def issue(selector="#logo", code="alt", kind="error", context="<img src='logo'>", message="needs alt"):
    return {"type": kind, "code": code, "selector": selector, "context": context, "message": message}


def report(rows=(), page=PAGE):
    return {"total": 1, "errors": len(rows), "passes": int(not rows), "results": {page: list(rows)}}


def diff(before, after):
    return compare(parse_report(before), parse_report(after))


class DiffTests(unittest.TestCase):
    def test_equal_totals_do_not_mask_regression(self):
        result, code = compare(read_report(ROOT / "examples/before.json"), read_report(ROOT / "examples/after.json"))
        self.assertEqual(code, 1)
        self.assertEqual(result["summary"]["fixed"], 1)
        self.assertEqual(result["summary"]["new"], 1)
        self.assertEqual(result["summary"]["visible_before"], result["summary"]["visible_after"])
        self.assertEqual(result["summary"]["moved"], 0)

    def test_clean_reports(self):
        result, code = diff(report(), report())
        self.assertEqual(code, 0)
        self.assertEqual(result["summary"]["new"], 0)

    def test_only_fixed(self):
        result, code = diff(report([issue()]), report())
        self.assertEqual(code, 0)
        self.assertEqual(result["summary"]["fixed"], 1)

    def test_new(self):
        result, code = diff(report(), report([issue()]))
        self.assertEqual(code, 1)
        self.assertEqual(result["summary"]["new"], 1)

    def test_same_selector_fingerprint_with_changed_context(self):
        result, code = diff(report([issue()]), report([issue(context="different")]))
        event = result["events"]["unchanged"][0]
        self.assertEqual(code, 0)
        self.assertEqual(event["before"]["fingerprint"], event["after"]["fingerprint"])
        self.assertTrue(event["details_changed"])
        self.assertNotIn("context", event["before"])

    def test_severity_change_is_visible(self):
        result, code = diff(report([issue(kind="warning")]), report([issue(kind="error")]))
        self.assertEqual(code, 1)
        self.assertEqual((result["summary"]["fixed"], result["summary"]["new"]), (1, 1))

    def test_rule_change_is_visible(self):
        result, code = diff(report([issue(code="a")]), report([issue(code="b")]))
        self.assertEqual(code, 1)
        self.assertEqual(result["summary"]["moved"], 0)
        self.assertEqual(result["summary"]["new"], 1)

    def test_unique_context_move_is_a_candidate_and_fails_gate(self):
        result, code = diff(report([issue("#old")]), report([issue("#new")]))
        self.assertEqual(code, 1)
        event = result["events"]["moved"][0]
        self.assertEqual(event["certainty"], "candidate")
        self.assertNotEqual(event["before"]["selector"], event["after"]["selector"])
        self.assertEqual(result["summary"]["new"], 0)

    def test_missing_context_does_not_infer_move(self):
        result, code = diff(report([issue("#old", context="")]), report([issue("#new", context="")]))
        self.assertEqual(code, 1)
        self.assertEqual(result["summary"]["moved"], 0)
        self.assertEqual(result["summary"]["new"], 1)

    def test_ambiguous_context_does_not_infer_move(self):
        result, _ = diff(
            report([issue("#old"), issue("#stay")]),
            report([issue("#new"), issue("#stay")]),
        )
        self.assertEqual(result["summary"]["moved"], 0)
        self.assertEqual(result["summary"]["fixed"], 1)
        self.assertEqual(result["summary"]["new"], 1)
        self.assertEqual(result["summary"]["unchanged"], 1)

    def test_duplicate_occurrences_are_not_deduplicated(self):
        result, code = diff(report([issue(), issue()]), report([issue(), issue(), issue()]))
        self.assertEqual(code, 1)
        self.assertEqual(result["summary"]["new"], 1)
        self.assertEqual(result["summary"]["unchanged"], 2)
        self.assertEqual(result["duplicates"][0]["before_count"], 2)
        self.assertEqual(result["duplicates"][0]["after_count"], 3)

    def test_duplicate_removal(self):
        result, code = diff(report([issue(), issue()]), report([issue()]))
        self.assertEqual(code, 0)
        self.assertEqual(result["summary"]["fixed"], 1)

    def test_duplicate_exact_details_are_paired_first(self):
        result, _ = diff(
            report([issue(context="B"), issue(context="A")]),
            report([issue(context="B")]),
        )
        self.assertFalse(result["events"]["unchanged"][0]["details_changed"])

    def test_permutation_does_not_change_results(self):
        old = [issue("#a"), issue("#a", context="different"), issue("#b")]
        new = [issue("#a", context="different"), issue("#c"), issue("#d", context="new")]
        expected = diff(report(old), report(new))
        for a in itertools.permutations(old):
            for b in itertools.permutations(new):
                self.assertEqual(diff(report(a), report(b)), expected)

    def test_missing_pages_are_not_repairs(self):
        result, code = diff(report([issue()]), report(page="https://example.test/second"))
        self.assertEqual(code, 2)
        self.assertEqual(result["summary"]["fixed"], 0)
        self.assertEqual(result["summary"]["new"], 0)
        self.assertEqual(result["summary"]["uncompared_pages"], 2)

    def test_scan_error_is_not_a_repair(self):
        failed = {"total": 1, "passes": 0, "errors": 0, "results": {PAGE: [{"message": "navigation timed out"}]}}
        result, code = diff(report([issue()]), failed)
        self.assertEqual(code, 2)
        self.assertEqual(result["summary"]["fixed"], 0)
        self.assertEqual(result["summary"]["uncompared_pages"], 1)

    def test_missing_selector_blocks_page(self):
        invalid = issue()
        del invalid["selector"]
        result, code = diff(report([issue()]), report([invalid]))
        self.assertEqual(code, 2)
        self.assertEqual(result["summary"]["fixed"], 0)

    def test_count_mismatch_blocks_gate(self):
        bad = report([issue()])
        bad["total"] = 2
        result, code = diff(bad, report([issue()]))
        self.assertEqual(code, 2)
        self.assertEqual(len(result["warnings"]), 1)

    def test_empty_reports_block_gate(self):
        result, code = diff({"results": {}}, {"results": {}})
        self.assertEqual(code, 2)
        self.assertTrue(result["warnings"])

    def test_missing_results_rejected(self):
        with self.assertRaises(InputError):
            parse_report({"errors": 1})

    def test_bad_metric_rejected(self):
        bad = report()
        bad["passes"] = True
        with self.assertRaises(InputError):
            parse_report(bad)

    def test_normalization_matches_case_and_default_port(self):
        result, code = diff(
            report([issue()], "HTTPS://Example.TEST:443/a"),
            report([issue()], "https://example.test/a")
        )
        self.assertEqual(code, 0)
        self.assertEqual(result["summary"]["unchanged"], 1)

    def test_preserve_distinct_routes(self):
        for suffix in ("", "?", "#", "?x=1&y=2", "?y=2&x=1", "/a", "/a/", "/%61"):
            self.assertEqual(canonical_url("https://example.test" + suffix), "https://example.test" + suffix)
        self.assertNotEqual(canonical_url("https://example.test/a#one"), canonical_url("https://example.test/a#two"))
        self.assertNotEqual(canonical_url("https://example.test/a"), canonical_url("https://example.test/a/"))

    def test_ipv6_and_file_urls(self):
        self.assertEqual(canonical_url("https://[2001:DB8::1]:443/a"), "https://[2001:db8::1]/a")
        self.assertEqual(canonical_url("https://[2001:db8::1]:8443/a"), "https://[2001:db8::1]:8443/a")
        self.assertEqual(canonical_url("file:///C:/Example/Test.html"), "file:///C:/Example/Test.html")

    def test_reject_credential_or_invalid_url(self):
        for url in ("https://user:secret@example.test/", "http://example.test:bad/", "relative.html", "https://example.test/\n", ""):
            with self.subTest(url=url), self.assertRaises(InputError):
                canonical_url(url)

    def test_normalized_alias_collision_rejected(self):
        with self.assertRaises(InputError):
            parse_report({"results": {"https://example.test/": [], "https://EXAMPLE.test:443/": []}})

    def test_selector_is_not_rewritten(self):
        a = issue("[aria-label='A B']")
        b = issue("[aria-label='A  B']", context="different")
        result, _ = diff(report([a]), report([b]))
        self.assertEqual(result["summary"]["new"], 1)

    def test_cross_page_changes_not_classified_as_moves(self):
        second = "https://example.test/second"
        baseline = {"results": {PAGE: [issue("#old")], second: []}}
        current = {"results": {PAGE: [], second: [issue("#new")]}}
        result, _ = diff(baseline, current)
        self.assertEqual(result["summary"]["moved"], 0)

    def test_json_duplicate_keys_and_invalid_constants_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "report.json"
            for content in ('{"results":{},"results":{}}', '{"results":{},"errors":NaN}'):
                file.write_text(content, encoding="utf-8")
                with self.assertRaises(InputError):
                    read_report(file)


class CLITests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / "a11y_diff.py"), *map(str, args)],
            capture_output=True, text=True, cwd=ROOT, timeout=10,
        )

    def test_example_text(self):
        result = self.run_cli("examples/before.json", "examples/after.json")
        self.assertEqual(result.returncode, 1)
        self.assertIn("NEW", result.stdout)
        self.assertIn("FIXED", result.stdout)
        self.assertIn("1 -> 1", result.stdout)
        self.assertEqual(result.stderr, "")

    def test_json_is_parseable_and_deterministic(self):
        args = ("examples/before.json", "examples/after.json", "--format", "json")
        first, second = self.run_cli(*args), self.run_cli(*args)
        self.assertEqual(first.returncode, 1)
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual(json.loads(first.stdout)["summary"]["new"], 1)

    def test_clean_exit(self):
        result = self.run_cli("examples/before.json", "examples/before.json")
        self.assertEqual(result.returncode, 0)

    def test_missing_file(self):
        result = self.run_cli("no-file.json", "examples/after.json")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Input error", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_invalid_cli_usage(self):
        self.assertEqual(self.run_cli().returncode, 2)

    def test_incomplete_coverage_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "report.json"
            f.write_text(json.dumps(report(page="https://different.example/")), encoding="utf-8")
            result = self.run_cli("examples/before.json", f, "--format", "json")
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stdout)["summary"]["uncompared_pages"], 2)


if __name__ == "__main__":
    unittest.main()
