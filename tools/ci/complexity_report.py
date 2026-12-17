"""Compare Ruff C901 scores in library code without importing the package.

Run `python tools/ci/complexity_report.py origin/main [HEAD]` from the repo
root with the Ruff version pinned in .github/workflows/complexity.yml.
The comparison starts at the merge base. Increases are advisory.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
from collections import Counter
from dataclasses import dataclass
from urllib.parse import quote

LIMIT = 10
LIBRARY = ("ultraplot/*.py", ":!ultraplot/tests/**", ":!ultraplot/externals/**")


def definitions(tree, scope=""):
    """Match methods and local functions by scope even when line numbers move."""
    for node in ast.iter_child_nodes(tree):
        prefix = scope
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            name = scope + node.name
            prefix = name + "."
            if not isinstance(node, ast.ClassDef):
                if any(
                    ast.unparse(d) in ("overload", "typing.overload")
                    for d in node.decorator_list
                ):
                    continue
                yield node.lineno, name
        yield from definitions(node, prefix)


def scores(source):
    # A threshold of zero asks Ruff to report every function, including score 1.
    output = subprocess.check_output(
        [
            "ruff",
            "check",
            "--isolated",
            "--no-cache",
            "--ignore-noqa",
            "--select=C901",
            "--config=lint.mccabe.max-complexity=0",
            "--output-format=json",
            "--exit-zero",
            "-",
        ],
        input=source,
    )
    by_line = {}
    for item in json.loads(output):
        match = re.search(r"\((\d+) > 0\)$", item["message"])
        if item["code"] != "C901" or not match:
            raise ValueError(f"Unexpected Ruff diagnostic: {item['message']}")
        by_line[item["location"]["row"]] = int(match[1])

    # Getters and setters can have identical qualified names.
    seen = Counter()
    result = {}
    for line, name in definitions(ast.parse(source)):
        seen[name] += 1
        result[name, seen[name]] = (line, by_line[line])
    return result


@dataclass(frozen=True)
class Change:
    path: str
    name: str
    line: int
    before: int | None
    after: int | None

    @property
    def status(self):
        if self.before is None:
            return "new"
        if self.after is None:
            return "removed"
        return "increased" if self.after > self.before else "decreased"

    @property
    def warn(self):
        return self.status == "increased" or (
            self.status == "new" and self.after > LIMIT
        )

    @property
    def delta(self):
        if self.before is None or self.after is None:
            return self.status
        return f"{self.after - self.before:+d}"


def git(*args):
    return subprocess.check_output(["git", *args])


def scores_at(ref, path):
    try:
        return scores(git("cat-file", "blob", f"{ref}:{path}"))
    except (SyntaxError, ValueError, KeyError) as error:
        raise ValueError(f"Cannot measure {path!r} at {ref}") from error


def changes(base, head):
    base = git("merge-base", base, head).decode().strip()
    diff = git("diff", "--name-status", "-z", "-M", base, head, "--", *LIBRARY)
    fields = iter(diff.decode().split("\0")[:-1])
    for status in fields:
        old_path = next(fields)
        path = next(fields) if status.startswith("R") else old_path
        old = {} if status == "A" else scores_at(base, old_path)
        new = {} if status == "D" else scores_at(head, path)
        for key in sorted(old.keys() | new.keys()):
            old_line, before = old.get(key, (0, None))
            line, after = new.get(key, (old_line, None))
            if before != after:
                yield Change(path, key[0], line, before, after)


def summary(rows):
    if not rows:
        return (
            "## Python complexity\n\nNo changes to library function counts or scores."
        )
    counts = Counter(row.status for row in rows)
    warnings = sum(row.warn for row in rows)
    # Unchanged scores cancel, so the net change needs no full-library scan.
    above = sum((row.after or 0) > LIMIT for row in rows) - sum(
        (row.before or 0) > LIMIT for row in rows
    )
    lines = [
        "## Python complexity",
        "",
        (
            f"**{warnings} warning{'s' if warnings != 1 else ''}** "
            f"— {counts['increased']} increased, {counts['decreased']} decreased, "
            f"{counts['new']} new, {counts['removed']} removed."
        ),
        "",
        f"Net change in library functions scoring above {LIMIT} is **{above:+d}**.",
        "",
        (
            "This check compares [Ruff C901](https://docs.astral.sh/ruff/rules/complex-structure/) "
            "scores for functions and methods. It warns on every increase in an existing "
            f"score and on new scores above {LIMIT}. Warnings do not block merging."
        ),
    ]
    detail = [row for row in rows if row.warn or row.status == "decreased"]
    if detail:
        lines.extend(
            [
                "",
                "| Location | Function | Before | After | Change |",
                "| --- | --- | ---: | ---: | ---: |",
            ]
        )
        for row in detail:
            path = quote(row.path, safe="/ ")
            lines.append(
                f"| `{path}:{row.line}` | `{row.name}` | {row.before or '—'} "
                f"| {row.after} | {row.delta} |"
            )
    return "\n".join(lines)


def annotation(row):
    # Escape workflow command properties, including unusual Git filenames.
    path = row.path.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    path = path.replace(":", "%3A").replace(",", "%2C")
    detail = (
        f"new score {row.after} exceeds {LIMIT}"
        if row.before is None
        else f"{row.before} -> {row.after} ({row.delta})"
    )
    return f"::warning file={path},line={row.line},title=McCabe complexity::{row.name} {detail}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("head", nargs="?", default="HEAD")
    args = parser.parse_args()
    rows = sorted(
        changes(args.base, args.head),
        key=lambda r: (not r.warn, -(r.after or 0), r.path, r.line),
    )
    report = summary(rows)
    print(report)
    if output := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(output, "a", encoding="utf-8") as file:
            print(report, file=file)
        for row in rows:
            if row.warn:
                print(annotation(row))


if __name__ == "__main__":
    main()
