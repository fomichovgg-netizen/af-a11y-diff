# Accessibility diff

Compare Pa11y CI reports by individual issue rather than a total error count. An accessibility improvement must not hide another regression.

[Install / verify](INSTALL.md) · [Full source ZIP](https://github.com/fomichovgg-netizen/af-a11y-diff/blob/main/af-a11y-diff.zip) · [SHA-256](https://github.com/fomichovgg-netizen/af-a11y-diff/blob/main/SHA256SUMS) · [Русский](README.ru.md) · [For AI coding assistants](AI-START.md)

Clone the repository or download and extract the complete ZIP. Both contain the same CLI, synthetic [examples](examples/) and [tests](tests/). No installation is required once you have the files.

### Example

Both synthetic reports have exactly one error. The logo's missing alt text is fixed, but a footer icon loses its alt text.

![Synthetic comparison: 1 visible issue before and after. The header-logo record disappears and a footer-icon issue appears; exit 1 requires review.](issue-diff.svg)

~~~sh
python3 -B a11y_diff.py examples/before.json examples/after.json
~~~

The first three lines are:

~~~
Compared 1 page(s); visible issues 1 -> 1.
New: 1 | Fixed: 1 | Unchanged: 0 | Possible moves: 0
Duplicate groups: 0 | Uncompared pages: 0
~~~

The synthetic fixture returns **exit code 1**, as expected.

Python 3.10+ recommended. No third-party Python packages, network access, account or API key. Tested on Python 3.12. This is a standalone report reader, not another scanner.

### Use on real reports

If Pa11y CI is already installed, export a baseline and a later report with its documented JSON option:

~~~sh
pa11y-ci --json > before.json
# After making changes, using the same page URLs and scan configuration:
pa11y-ci --json > after.json
python3 a11y_diff.py before.json after.json --format json
~~~

Set the Pa11y CI default **and all page-specific thresholds to 0** before both scans. Matching nonzero thresholds is not enough: Pa11y CI can omit issue lists when the count is under the configured threshold. Keep runners, browser, viewport, WCAG standard, filters, pages and login state equivalent. This tool cannot recover suppressed issues or verify the settings from plain JSON reports.

| Exit code | Meaning |
|:--|:--|
| 0 | No new visible issue or possible move; compared coverage is available |
| 1 | At least one new visible issue or possible move; review required |
| 2 | Invalid input, unmatched pages, scan errors or internally inconsistent coverage |

Results use the documented Pa11y CI report shape: a root results object mapping page URLs to issue arrays. Each issue needs string type (error/warning/notice), code and selector; context and message are optional.

### How matching works

- URL identity normalizes HTTP(S) scheme, host and explicit default port; paths, query strings, fragments, percent-encoding and even empty delimiters stay distinct. File URLs are matched literally. Credentials in URLs are rejected. Different origins are not automatically equated.
- A SHA-256 fingerprint is computed from URL, issue type, code and exact selector. It identifies report records, not a physical DOM node. Changed context/message with unchanged identity is marked in JSON as details_changed.
- Repeated fingerprints are counted as a multiset; equal records are matched first. A duplicate group reports both occurrence counts. Input ordering does not change the result.
- Fixed and new mean a record disappeared or appeared in comparable reports, not a verified repair or diagnosis. A possible move is suggested only when a unique, nonempty, identical context and message accompanies the same issue type, rule and page but a different selector. This is a hypothesis; it blocks a green CI result. Ambiguous changes stay separate.
- A missing page, scan error or unidentified issue blocks that page's comparison and gives exit 2. A malformed top-level file or duplicate JSON key gives exit 2. If provided, inconsistent aggregate counts also give exit 2.

This does not prove WCAG conformance, infer a site's DOM identity, or replace human accessibility reviews. Run comparisons against equivalent URLs, not different environments. URLs and selectors may contain private information; review JSON output before sharing. The tool does not include raw context or messages in its diff.

### Tests

~~~sh
python3 -m unittest discover -s tests -v
~~~

### Upstream and licensing

The motivation is [Pa11y CI issue #352](https://github.com/pa11y/pa11y-ci/issues/352). See the [official JSON export instructions](https://github.com/pa11y/pa11y-ci#json-output) and its [report generation behavior](https://github.com/pa11y/pa11y-ci/blob/main/lib/pa11y-ci.js). This independent implementation uses original code and synthetic example data; it is not affiliated with Pa11y.

Original materials are licensed under the [MIT License](LICENSE). Referenced third-party materials remain subject to their own terms.
