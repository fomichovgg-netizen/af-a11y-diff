#!/usr/bin/env python3
"""Compare the issue lists visible in two Pa11y CI JSON reports."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit


class InputError(ValueError):
    """Report could not be interpreted without guessing."""


def canonical_url(value):
    """Normalize only HTTP(S) scheme, host and explicit default port.

    Preserve paths, query strings, percent-encoding, fragments and empty
    delimiters. Do not equate different origins or assume redirects.
    """
    if not isinstance(value, str) or not value or any(
        c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value
    ):
        raise InputError("invalid page URL")
    try:
        parts = urlsplit(value)
        if parts.scheme == "file":
            if not parts.path.startswith("/") or parts.username is not None:
                raise InputError("invalid file URL")
            return value  # File paths and hosts may be case-sensitive.
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise InputError("expected an absolute HTTP(S) or file URL")
        if parts.username is not None or parts.password is not None:
            raise InputError("credentials in URL are not supported")
        # No implicit aliases for encoded/decorated host spellings.
        if "\\" in parts.netloc:
            raise InputError("invalid host")
        port = parts.port
        hostname = parts.hostname.lower()
        host = f"[{hostname}]" if ":" in hostname else hostname
        default = 80 if parts.scheme == "http" else 443
        if port is not None and port != default:
            host += f":{port}"
        # urlsplit removes empty delimiters, so preserve the original suffix.
        start = value.find("://")
        if start < 0:
            raise InputError("expected absolute URL")
        offset = start + 3 + len(parts.netloc)
        return f"{parts.scheme}://{host}{value[offset:]}"
    except ValueError as exc:
        # Never reproduce potentially private URLs or URL credentials.
        raise InputError("unsupported or invalid page URL") from exc


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError("JSON object has a duplicate key")
        result[key] = value
    return result


def _invalid_constant(_):
    raise InputError("non-finite JSON number")


def read_report(path):
    try:
        raw = json.loads(
            Path(path).read_text(encoding="utf-8-sig"),
            object_pairs_hook=_unique_pairs,
            parse_constant=_invalid_constant,
        )
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise InputError("unable to read a valid UTF-8 JSON report") from exc
    return parse_report(raw)


@dataclass(frozen=True, order=True)
class Issue:
    page: str
    severity: str
    code: str
    selector: str
    context: str
    message: str

    @property
    def key(self):
        return self.page, self.severity, self.code, self.selector

    @property
    def evidence(self):
        # Context and message alone are not stable identifiers.
        return self.page, self.severity, self.code, self.context, self.message

    def public(self):
        fingerprint = hashlib.sha256(
            json.dumps(self.key, ensure_ascii=True, separators=(",", ":")).encode("ascii")
        ).hexdigest()
        return {
            "page": self.page,
            "type": self.severity,
            "code": self.code,
            "selector": self.selector,
            "fingerprint": fingerprint,
        }


@dataclass
class Report:
    pages: dict
    unavailable: dict
    warnings: tuple


def _issue(page, row):
    if not isinstance(row, dict):
        raise InputError("unexpected issue record")
    items = tuple(row.get(field) for field in ("type", "code", "selector"))
    if not all(isinstance(item, str) and item.strip() for item in items):
        raise InputError("missing issue identity or scan error")
    severity, code, selector = items
    if severity not in ("error", "warning", "notice"):
        raise InputError("unknown issue type")
    optional = tuple(row.get(field, "") for field in ("context", "message"))
    if not all(isinstance(item, str) for item in optional):
        raise InputError("invalid issue context or message")
    return Issue(page, severity, code, selector, *optional)


def parse_report(raw):
    if not isinstance(raw, dict) or not isinstance(raw.get("results"), dict):
        raise InputError("expected a Pa11y CI report with a results object")
    pages, unavailable, seen, warnings = {}, {}, set(), []
    for original_url, records in raw["results"].items():
        page = canonical_url(original_url)
        if page in seen:
            raise InputError("multiple result keys normalize to the same URL")
        seen.add(page)
        if not isinstance(records, list):
            unavailable[page] = "unexpected page result"
            continue
        try:
            pages[page] = sorted(_issue(page, record) for record in records)
        except InputError:
            # One malformed item may indicate the whole page did not scan.
            unavailable[page] = "scan error or missing issue identity"
    for field in ("total", "passes", "errors"):
        if field in raw and (type(raw[field]) is not int or raw[field] < 0):
            raise InputError(f"invalid {field} count")
    if len(seen) != raw.get("total", len(seen)):
        warnings.append("total does not match distinct pages; possible omitted or repeated scans")
    if not unavailable:
        if raw.get("passes", sum(not rows for rows in pages.values())) != sum(
            not rows for rows in pages.values()
        ):
            warnings.append("passes count does not match visible results")
        if raw.get("errors", sum(map(len, pages.values()))) != sum(map(len, pages.values())):
            warnings.append("errors count does not match visible results")
    if not seen:
        warnings.append("report has no page results")
    return Report(pages, unavailable, tuple(sorted(warnings)))


def _group(items, key):
    groups = defaultdict(list)
    for item in items:
        groups[key(item)].append(item)
    return groups


def _event(before=None, after=None, **extra):
    result = {**extra}
    if before is not None:
        result["before"] = before.public()
    if after is not None:
        result["after"] = after.public()
    return result


def _pair_exact(left, right):
    """Pair a multiset by fingerprint, favoring matching context and message."""
    # Sorted construction ensures input order does not affect output.
    remaining_left, remaining_right, pairs = [], [], []
    left_by_value, right_by_value = _group(left, lambda x: x), _group(right, lambda x: x)
    for value in sorted(left_by_value.keys() | right_by_value.keys()):
        old, new = left_by_value.get(value, []), right_by_value.get(value, [])
        same = min(len(old), len(new))
        pairs.extend(zip(old[:same], new[:same]))
        remaining_left.extend(old[same:])
        remaining_right.extend(new[same:])
    same = min(len(remaining_left), len(remaining_right))
    pairs.extend(zip(remaining_left[:same], remaining_right[:same]))
    return pairs, remaining_left[same:], remaining_right[same:]


def compare(before, after):
    shared = before.pages.keys() & after.pages.keys()
    all_pages = before.pages.keys() | after.pages.keys() | before.unavailable.keys() | after.unavailable.keys()
    skipped = []
    for page in sorted(all_pages - shared):
        skipped.append({
            "page": page,
            "before": before.unavailable.get(page, "present" if page in before.pages else "absent"),
            "after": after.unavailable.get(page, "present" if page in after.pages else "absent"),
        })
    older = [issue for page in sorted(shared) for issue in before.pages[page]]
    newer = [issue for page in sorted(shared) for issue in after.pages[page]]
    left, right = _group(older, lambda item: item.key), _group(newer, lambda item: item.key)
    events = {name: [] for name in ("fixed", "new", "unchanged", "moved")}
    duplicates, unmatched_old, unmatched_new = [], [], []
    for key in sorted(left.keys() | right.keys()):
        old, new = left.get(key, []), right.get(key, [])
        if max(len(old), len(new)) > 1:
            duplicates.append({
                **(old or new)[0].public(),
                "before_count": len(old),
                "after_count": len(new),
            })
        pairs, lost, added = _pair_exact(old, new)
        for a, b in pairs:
            events["unchanged"].append(_event(a, b, details_changed=a != b))
        unmatched_old.extend(lost)
        unmatched_new.extend(added)

    # Move hints only: exact context+message and a single occurrence on both
    # sides for the same page, rule and severity, with different selectors.
    # An element could be independently replaced with identical markup.
    old_evidence = _group(older, lambda item: item.evidence)
    new_evidence = _group(newer, lambda item: item.evidence)
    old_residual = _group(unmatched_old, lambda item: item.evidence)
    new_residual = _group(unmatched_new, lambda item: item.evidence)
    for evidence in sorted(old_residual.keys() | new_residual.keys()):
        old, new = old_residual.get(evidence, []), new_residual.get(evidence, [])
        if (
            len(old) == len(new) == 1
            and len(old_evidence[evidence]) == len(new_evidence[evidence]) == 1
            and old[0].context.strip()
            and old[0].message.strip()
            and old[0].selector != new[0].selector
        ):
            events["moved"].append(_event(
                old[0], new[0], certainty="candidate",
                reason="unique identical rule, severity, context and message on the same page",
            ))
        else:
            events["fixed"].extend(_event(before=item) for item in old)
            events["new"].extend(_event(after=item) for item in new)

    # Pages missing or untrustworthy are never called fixed or new.
    warnings = [
        {"report": name, "message": warning}
        for name, report in (("before", before), ("after", after))
        for warning in report.warnings
    ]
    summary = {name: len(items) for name, items in events.items()}
    summary["duplicate_groups"] = len(duplicates)
    summary["uncompared_pages"] = len(skipped)
    summary["compared_pages"] = len(shared)
    summary["visible_before"] = len(older)
    summary["visible_after"] = len(newer)
    report = {
        "schema_version": 1,
        "summary": summary,
        "events": events,
        "duplicates": duplicates,
        "uncompared": skipped,
        "warnings": warnings,
    }
    # Untrustworthy coverage must not give a green CI result.
    exit_code = 2 if skipped or warnings else int(bool(events["new"] or events["moved"]))
    return report, exit_code


def _display_issue(record):
    return json.dumps(
        [record["page"], record["type"], record["code"], record["selector"]],
        ensure_ascii=True,
    )


def as_text(result):
    s = result["summary"]
    lines = [
        f"Compared {s['compared_pages']} page(s); visible issues {s['visible_before']} -> {s['visible_after']}.",
        f"New: {s['new']} | Fixed: {s['fixed']} | Unchanged: {s['unchanged']} | Possible moves: {s['moved']}",
        f"Duplicate groups: {s['duplicate_groups']} | Uncompared pages: {s['uncompared_pages']}",
    ]
    for kind in ("new", "fixed", "moved"):
        for record in result["events"][kind]:
            if kind == "moved":
                lines.append(f"POSSIBLE MOVE {_display_issue(record['before'])} -> {_display_issue(record['after'])}")
            else:
                lines.append(f"{kind.upper()} {_display_issue(record['after' if kind == 'new' else 'before'])}")
    for record in result["uncompared"]:
        lines.append("UNCOMPARED " + json.dumps(record, ensure_ascii=True))
    for warning in result["warnings"]:
        lines.append(f"WARNING [{warning['report']}] {warning['message']}")
    lines.append("Visible records only. Use threshold 0 and equivalent scan settings; verify moves and fixes.")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", help="baseline Pa11y CI JSON report")
    parser.add_argument("after", help="current Pa11y CI JSON report")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    try:
        result, rc = compare(read_report(args.before), read_report(args.after))
    except InputError as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=True))
    else:
        print(as_text(result))
    return rc


if __name__ == "__main__":
    sys.exit(main())
