"""Regression tests for the advisory complexity check using the real Ruff CLI."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import complexity_report as report

requires_ruff = unittest.skipUnless(
    shutil.which("ruff"), "requires the CI Ruff executable"
)


def function(name, score):
    return f"def {name}(x):\n" + "    if x: pass\n" * (score - 1) + "    return x\n"


class TestComplexity(unittest.TestCase):
    @requires_ruff
    def test_scopes_and_repeated_definitions(self):
        scores = report.scores(b"""
class A:
    @property
    def size(self): return 1
    @size.setter
    def size(self, n):
        if n: pass

class B:
    @overload
    def size(self, n: int): ...
    async def size(self, n):
        def local():
            if n: return n
        return local()
""")
        self.assertEqual(scores["A.size", 1][1], 1)
        self.assertEqual(scores["A.size", 2][1], 2)
        self.assertEqual(scores["B.size.local", 1][1], 2)
        self.assertIn(("B.size", 1), scores)
        self.assertEqual(len(scores), 4)

    @requires_ruff
    def test_invalid_source_is_not_reported_as_clean(self):
        with self.assertRaises((SyntaxError, ValueError)):
            report.scores(b"def broken(")

    def test_existing_scores_and_threshold_crossings(self):
        rows = [
            report.Change("lib.py", "growth", 1, 1, 2),
            report.Change("lib.py", "crossing", 2, 10, 11),
            report.Change("lib.py", "simplified", 3, 11, 10),
            report.Change("lib.py", "removed", 4, 20, None),
        ]
        self.assertEqual([row.warn for row in rows], [True, True, False, False])
        self.assertIn("above 10 is **-1**", report.summary(rows))
        self.assertIn("**1 warning**", report.summary(rows[:1]))
        self.assertIn("No changes", report.summary([]))

    def test_escaped_filename(self):
        row = report.Change("ultraplot/a,b:%0A\nfile.py", "plot", 3, 1, 2)
        self.assertIn(
            "file=ultraplot/a%2Cb%3A%250A%0Afile.py,line=3", report.annotation(row)
        )
        self.assertNotIn("\nfile.py", report.summary([row]))

    @requires_ruff
    def test_pull_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lib = root / "ultraplot"
            lib.mkdir()

            def git(*args):
                subprocess.run(
                    ["git", *args], cwd=root, check=True, capture_output=True
                )

            def commit():
                git("add", ".")
                git("commit", "--no-gpg-sign", "-m", "fixture")

            git("init", "-b", "main")
            git("config", "user.name", "CI")
            git("config", "user.email", "ci@example.org")
            old = lib / "old.py"
            stable = function("stable", 18)
            old.write_text(function("rise", 2) + function("fall", 5) + stable)
            (lib / "deleted.py").write_text(function("deleted", 12))
            commit()
            git("switch", "-c", "feature")
            old.rename(lib / "new name.py")
            (lib / "new name.py").write_text(
                "# ruff: noqa\n" + function("rise", 3) + function("fall", 4) + stable
            )
            (lib / "added.py").write_text(function("small", 10) + function("large", 11))
            (lib / "deleted.py").unlink()
            for directory in (lib / "tests", lib / "externals", root / "docs"):
                directory.mkdir()
                (directory / "ignore.py").write_text(function("ignored", 12))
            commit()
            git("switch", "main")
            (lib / "unrelated.py").write_text(function("unrelated", 13))
            commit()

            summary = root / "summary.md"
            result = subprocess.run(
                [sys.executable, report.__file__, "main", "feature"],
                cwd=root,
                env={**os.environ, "GITHUB_STEP_SUMMARY": str(summary)},
                capture_output=True,
                text=True,
                check=True,
            )
            markdown = summary.read_text()
            self.assertIn("1 increased, 1 decreased, 2 new, 1 removed", markdown)
            self.assertIn("`fall` | 5 | 4 | -1", markdown)
            self.assertIn("`rise` | 2 | 3 | +1", markdown)
            self.assertNotIn("stable", markdown)
            self.assertEqual(result.stdout.count("::warning "), 2)
            self.assertIn("file=ultraplot/new name.py,line=2,", result.stdout)
            self.assertIn("rise 2 -> 3 (+1)", result.stdout)
            self.assertIn("large new score 11", result.stdout)
