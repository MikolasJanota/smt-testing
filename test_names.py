"""Name coverage checks and an optional direct test of the typed QF_UF reader."""

import ctypes as c
import os
import unittest

import run


class Diagnostic(c.Structure):
    _fields_ = [("message", c.c_char_p), ("offset", c.c_size_t)]


class Names(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = [
            r
            for r in run.corpus(run.ROOT)
            if r["suite"] in ("names", "names-invalid", "shadowing")
        ]

    def test_pairs(self):
        # SMT-LIB 2.7 sections 3.1 and 3.11, plus a keyword and a numeral.
        words = [
            "BINARY",
            "DECIMAL",
            "HEXADECIMAL",
            "NUMERAL",
            "STRING",
            "_",
            "!",
            "as",
            "lambda",
            "let",
            "exists",
            "forall",
            "match",
            "par",
            "assert",
            "check-sat",
            "check-sat-assuming",
            "declare-const",
            "declare-datatype",
            "declare-datatypes",
            "declare-fun",
            "declare-sort",
            "declare-sort-parameter",
            "define-const",
            "define-fun",
            "define-fun-rec",
            "define-funs-rec",
            "define-sort",
            "echo",
            "exit",
            "get-assertions",
            "get-assignment",
            "get-info",
            "get-model",
            "get-option",
            "get-proof",
            "get-unsat-assumptions",
            "get-unsat-core",
            "get-value",
            "pop",
            "push",
            "reset",
            "reset-assertions",
            "set-info",
            "set-logic",
            "set-option",
            ":named",
            "17",
        ]
        cases = {
            (r["suite"], (run.ROOT / r["file"]).read_bytes(), tuple(r["expected"]))
            for r in self.rows
        }
        for word in words:
            with self.subTest(word=word):
                bare = f"(set-logic QF_UF)\n(declare-const {word} Bool)\n"
                quoted = f"(set-logic QF_UF)\n(declare-const |{word}| Bool)\n(assert |{word}|)\n(assert (not |{word}|))\n(check-sat)\n"
                self.assertIn(("names-invalid", bare.encode(), ("reject",)), cases)
                self.assertIn(("names", quoted.encode(), ("unsat",)), cases)

    @unittest.skipUnless(
        os.environ.get("SMTLIBC"), "set SMTLIBC to the typed reader shared library"
    )
    def test_typed_uf(self):
        lib = c.CDLL(os.environ["SMTLIBC"])
        lib.smt_parse_uf.argtypes = [c.c_char_p, c.c_size_t, c.POINTER(Diagnostic)]
        lib.smt_parse_uf.restype = c.c_void_p
        lib.smt_problem_free.argtypes = [c.c_void_p]
        lib.smt_problem_free.restype = None
        for row in self.rows:
            if row["logic"] != "QF_UF":
                continue
            with self.subTest(case=row["id"]):
                data = (run.ROOT / row["file"]).read_bytes()
                diag = Diagnostic()
                problem = lib.smt_parse_uf(data, len(data), c.byref(diag))
                accepted = bool(problem)
                if accepted:
                    lib.smt_problem_free(problem)
                else:
                    self.assertTrue(diag.message)
                self.assertEqual(accepted, row["expected"] != ["reject"], diag.message)
