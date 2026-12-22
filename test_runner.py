"""Exercise the runner with temporary files and simulated solver responses."""

import argparse
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run


class RunnerTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.source = self.root / "cases/parser/QF_UF/example.smt2"
        self.source.parent.mkdir(parents=True)
        self.source.write_bytes(b"(assert false)\r\n(check-sat)\r\n")
        self.row = {
            "id": "parser/QF_UF/example",
            "file": "cases/parser/QF_UF/example.smt2",
            "suite": "parser",
            "logic": "QF_UF",
            "expected": ["unsat"],
            "description": "Contradiction",
            "sha256": run.digest(self.source),
        }
        self.manifest = self.root / "cases.json"
        self.manifest.write_text(json.dumps([self.row]))
        self.args = argparse.Namespace(
            blazing=None,
            allow_success=False,
            solver=["s", "{input}", "{proof}"],
            checker=["c", "{proof}", "{input}"],
            timeout=1,
        )
        root = patch.object(run, "ROOT", self.root)
        root.start()
        self.addCleanup(root.stop)

    def test_encoding_selection(self):
        probe = dict(
            self.row,
            id="utf8-invalid/QF_UF/overlong",
            suite="utf8-invalid",
            expected=["reject"],
        )
        for options, count in [
            ([], 1),
            (["--suite", "utf8-invalid"], 1),
            (["--case", "utf8-invalid/QF_UF/overlong"], 1),
        ]:
            output = io.StringIO()
            with (
                patch.object(sys, "argv", ["run.py", "--list", *options]),
                patch.object(run, "corpus", return_value=[self.row, probe]),
                contextlib.redirect_stdout(output),
            ):
                self.assertEqual(run.main(), 0)
            lines = output.getvalue().splitlines()
            self.assertEqual(len(lines), count)
            self.assertTrue(
                all(line.startswith("utf8-invalid/") == bool(options) for line in lines)
            )

    def test_encoding_check(self):
        path = self.root / "cases/utf8-invalid/QF_UF/example.smt2"
        path.parent.mkdir(parents=True)
        self.source.rename(path)
        row = dict(
            self.row,
            suite="utf8-invalid",
            file=path.relative_to(self.root).as_posix(),
            id="utf8-invalid/QF_UF/example",
            expected=["reject"],
        )
        self.manifest.write_text(json.dumps([row]))
        with self.assertRaisesRegex(ValueError, "UTF-8 classification"):
            run.corpus(self.root)

    def test_manifest(self):
        self.assertEqual(run.corpus(self.root), [self.row])
        for entries in (
            [self.row, self.row],
            [dict(self.row, file="../a.smt2")],
            [dict(self.row, expected=["reject"])],
            [],
        ):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                self.manifest.write_text(json.dumps(entries))
                run.corpus(self.root)

    def test_unlisted(self):
        self.source.with_name("extra.smt2").touch()
        with self.assertRaisesRegex(ValueError, "unlisted"):
            run.corpus(self.root)

    def test_changed_bytes(self):
        self.source.write_bytes(self.source.read_bytes().replace(b"\r", b""))
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            run.corpus(self.root)

    def test_rejection(self):
        for code, out, err, want in [
            (1, '(error "bad input")', "", "pass"),
            (2, "", "syntax error at line 2", "pass"),
            (0, "", "", "no-rejection-diagnostic"),
            (1, "", "error: unknown flag", "no-rejection-diagnostic"),
            (1, "unsupported", "parse error", "unsupported"),
            (0, "sat", "parse error", "unexpected-answer"),
            (-11, "", "parse error", "crash"),
            (1, "", "parse error\nAddressSanitizer", "crash"),
        ]:
            with self.subTest(out=out, err=err):
                self.assertEqual(run.verdict(["reject"], code, out, err), want)

    def test_located_diagnostic(self):
        message = "At line 2: syntax error, unexpected TK_SYM"
        self.assertEqual(run.verdict(["reject"], 0, message, ""), "pass")
        self.assertEqual(run.verdict(["sat"], 0, "sat", message), "error")

    def test_blazing(self):
        for expected, code, err, status in [
            ("accept", 0, "Successfully read SMT-LIB file", "pass"),
            ("reject", 0, "Successfully read SMT-LIB file", "unexpected-accept"),
            ("reject", 1, "Error parsing file: expected term", "pass"),
            ("reject", 1, "Nonstandard command: |assert|", "pass"),
            ("accept", 1, "Nonstandard command: mystery", "unexpected-reject"),
            ("accept", 1, "Error lexing file: bad token", "unexpected-reject"),
            ("reject", 1, "Error reading file: unavailable", "driver-error"),
            ("reject", 101, "thread panicked at line 10", "crash"),
        ]:
            self.assertEqual(run.blazing_verdict([expected], code, "", err), status)

    def test_order(self):
        for out, want in [
            ("sat\nunsat", "pass"),
            ("unsat\nsat", "wrong-output"),
            ("sat", "wrong-output"),
            ("sat\nunknown", "unknown"),
            ("unsupported\nsat", "unsupported"),
        ]:
            self.assertEqual(run.verdict(["sat", "unsat"], 0, out, ""), want)

    def test_acknowledgments(self):
        out = "success\nsat\nsuccess"
        self.assertEqual(run.verdict(["sat"], 0, out, ""), "wrong-output")
        self.assertEqual(run.verdict(["sat"], 0, out, "", True), "pass")
        self.assertEqual(run.verdict(["sat"], 0, "success", "", True), "wrong-output")

    def test_proof(self):
        def simulate(argv, timeout):
            if argv[0] == "s":
                self.assertEqual(argv[1], str(self.source))
                Path(argv[2]).write_bytes(b"proof")
                return 0, "unsat", ""
            self.assertEqual(argv[2], str(self.source))
            self.assertEqual(Path(argv[1]).read_bytes(), b"proof")
            return rc, answer, ""

        for rc, answer, want in [
            (0, "valid", "pass"),
            (0, "holey", "checker-failed"),
            (1, "valid", "checker-failed"),
        ]:
            with patch.object(run, "invoke", side_effect=simulate):
                self.assertEqual(run.run_case(self.row, self.args)["status"], want)

    def test_missing_proof(self):
        with patch.object(run, "invoke", return_value=(0, "unsat", "")):
            self.assertEqual(
                run.run_case(self.row, self.args)["status"], "missing-proof"
            )

    def test_input_change(self):
        def change(argv, timeout):
            Path(argv[1]).write_bytes(b"")
            return 0, "unsat", ""

        with patch.object(run, "invoke", side_effect=change):
            self.assertEqual(
                run.run_case(self.row, self.args)["status"], "input-changed"
            )

    def test_timeout(self):
        with patch.object(run, "invoke", side_effect=subprocess.TimeoutExpired("s", 1)):
            self.assertEqual(
                run.run_case(self.row, self.args)["status"], "solver-timeout"
            )

    def test_empty_selection(self):
        with (
            patch.object(sys, "argv", ["run.py", "--list", "--case", "absent"]),
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit) as raised,
        ):
            run.main()
        self.assertEqual(raised.exception.code, 2)
