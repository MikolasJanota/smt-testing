"""Run selected SMT-LIB cases without editing their input files."""

import argparse
import hashlib
import json
import math
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SINGLE = ("parser", "nary", "lexical", "unicode", "names")
SYNTAX_ERRORS = ("syntax", "unicode-invalid", "utf8-invalid", "names-invalid")
SUITES = (*SINGLE, "incremental", *SYNTAX_ERRORS, "typing", "shadowing")
LOGICS = ("QF_UF", "QF_LRA")
DIAGNOSTIC = re.compile(
    r"(?im)^\s*(?:\(error\b|(?:at line [0-9]+:[ \t]*)?(?:parse|syntax|type) error\b)"
)
ERROR = re.compile(r"(?im)^\s*error\b")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def corpus(root):
    rows = json.loads((root / "cases.json").read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("expected a nonempty array in cases.json")
    paths = set()
    for row in rows:
        suite, logic, slug = row["id"].split("/")
        if (
            suite not in SUITES
            or logic not in LOGICS
            or not re.fullmatch("[a-z0-9-]+", slug)
            or row["suite"] != suite
            or row["logic"] != logic
            or not row["description"].strip()
        ):
            raise ValueError(f"invalid metadata for {row['id']}")
        path = root / "cases" / suite / logic / (slug + ".smt2")
        if (
            row["file"] != path.relative_to(root).as_posix()
            or path in paths
            or path.resolve() != path
            or not path.is_file()
        ):
            raise ValueError(f"duplicate, missing or invalid path: {path}")
        paths.add(path)
        if digest(path) != row["sha256"]:
            raise ValueError(f"input hash mismatch: {path}")
        want = row["expected"]
        if suite in ("unicode", "unicode-invalid", "utf8-invalid"):
            try:
                path.read_bytes().decode("utf-8")
                valid_utf8 = True
            except UnicodeDecodeError:
                valid_utf8 = False
            if valid_utf8 == (suite == "utf8-invalid"):
                raise ValueError(f"wrong UTF-8 classification: {path}")
        if suite in SYNTAX_ERRORS or suite in ("typing", "shadowing"):
            ok = want == ["reject"]
        else:
            ok = (
                isinstance(want, list)
                and all(x in ("sat", "unsat") for x in want)
                and (len(want) >= 2 if suite == "incremental" else len(want) == 1)
            )
        if not ok:
            raise ValueError(f"invalid expected answers: {path}")
    if set((root / "cases").rglob("*.smt2")) != paths:
        raise ValueError("unlisted SMT-LIB file under cases/")
    return rows


def command(template, source, proof):
    return [
        word.replace("{input}", str(source)).replace("{proof}", str(proof))
        for word in template
    ]


def invoke(argv, timeout):
    proc = subprocess.Popen(
        argv,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        if os.name == "posix":
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        else:
            proc.kill()
        proc.communicate()
        raise
    return proc.returncode, out.decode(errors="replace"), err.decode(errors="replace")


def verdict(expected, code, out, err, allow_success=False):
    lines = [s.strip() for s in out.splitlines() if s.strip()]
    if allow_success:
        lines = [line for line in lines if line != "success"]
    if (
        code < 0
        or code >= 128
        or re.search(r"Sanitizer|runtime error:|assertion .*failed", err, re.IGNORECASE)
    ):
        return "crash"
    if "unsupported" in lines:
        return "unsupported"
    messages = out + "\n" + err
    if expected == ["reject"]:
        if any(s in ("sat", "unsat", "unknown") for s in lines):
            return "unexpected-answer"
        if code in (0, 1, 2) and DIAGNOSTIC.search(messages):
            return "pass"
        return "no-rejection-diagnostic"
    if code or DIAGNOSTIC.search(messages) or ERROR.search(messages):
        return "error"
    if "unknown" in lines:
        return "unknown"
    return "pass" if lines == expected else "wrong-output"


def blazing_verdict(expected, code, out, err):
    # check_syntax returns Err(u32) on failure. Rust prints the number on
    # stderr and uses exit 1 for every Err, including I/O and version errors.
    if code < 0 or code >= 128 or "panicked at" in err:
        return "crash"
    if code == 0 and not out and err.strip() == "Successfully read SMT-LIB file":
        return "pass" if expected == ["accept"] else "unexpected-accept"
    if (
        code == 1
        and not out
        and err.startswith(
            ("Error lexing file:", "Error parsing file:", "Nonstandard command:")
        )
    ):
        return "pass" if expected == ["reject"] else "unexpected-reject"
    return "driver-error"


def run_case(row, args):
    path = ROOT / row["file"]
    result = {"id": row["id"], "sha256": row["sha256"], "expected": row["expected"]}
    if args.blazing:
        result["expected"] = ["reject" if row["suite"] in SYNTAX_ERRORS else "accept"]
    with tempfile.TemporaryDirectory(prefix="smt-case-") as tmp:
        proof = Path(tmp) / "proof.alethe"
        stage = "parser" if args.blazing else "solver"
        try:
            code, out, err = invoke(
                command(args.blazing or args.solver, path, proof), args.timeout
            )
            result.update(
                exit=code,
                stdout=out[:1024],
                stderr=err[:1024],
                status=blazing_verdict(result["expected"], code, out, err)
                if args.blazing
                else verdict(row["expected"], code, out, err, args.allow_success),
            )
            if digest(path) != row["sha256"]:
                result["status"] = "input-changed"
            if result["status"] == "pass" and args.checker:
                if row["expected"] == ["sat"]:
                    if proof.exists():
                        result["status"] = "unexpected-proof"
                elif not proof.is_file() or not proof.stat().st_size:
                    result["status"] = "missing-proof"
                else:
                    stage = "checker"
                    result["proof_sha256"] = digest(proof)
                    rc, output, errors = invoke(
                        command(args.checker, path, proof), args.timeout
                    )
                    result.update(
                        checker_exit=rc,
                        checker_stdout=output[:1024],
                        checker_stderr=errors[:1024],
                    )
                    if (
                        rc
                        or output.strip() != "valid"
                        or ERROR.search(errors)
                        or DIAGNOSTIC.search(errors)
                    ):
                        result["status"] = "checker-failed"
                    elif digest(proof) != result["proof_sha256"]:
                        result["status"] = "proof-changed"
        except subprocess.TimeoutExpired:
            result["status"] = stage + "-timeout"
        except OSError as e:
            result.update(status=stage + "-io-error", detail=str(e))
        if not path.is_file() or digest(path) != row["sha256"]:
            result["status"] = "input-changed"
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "--verify", action="store_true", help="check metadata, file coverage and hashes"
    )
    action.add_argument("--list", action="store_true")
    action.add_argument(
        "--solver", type=shlex.split, help="command with {input}, optionally {proof}"
    )
    action.add_argument(
        "--blazing",
        type=shlex.split,
        help="blazing-smtlib check_syntax command with {input}",
    )
    cli.add_argument(
        "--checker", type=shlex.split, help="proof checker with {proof} and {input}"
    )
    cli.add_argument(
        "--allow-success",
        action="store_true",
        help="ignore standalone success acknowledgments",
    )
    cli.add_argument("--logic", choices=LOGICS)
    cli.add_argument(
        "--suite",
        action="append",
        choices=SUITES,
        help="repeatable, utf8-invalid is opt-in",
    )
    cli.add_argument("--case", help="exact case id")
    cli.add_argument("--timeout", type=float, default=10, help="seconds per process")
    cli.add_argument("--jsonl", type=Path, help="create a fresh result file")
    a = cli.parse_args()
    try:
        rows = corpus(ROOT)
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
        cli.error(str(exc))
    rows = [
        r
        for r in rows
        if (r["suite"] != "utf8-invalid" or a.case or a.suite)
        and (not a.suite or r["suite"] in a.suite)
        and (not a.logic or r["logic"] == a.logic)
        and (a.case is None or a.case == r["id"])
    ]
    if not rows:
        cli.error("selection matches no cases")
    if not a.solver and (a.checker is not None or a.allow_success):
        cli.error("--checker and --allow-success require --solver")
    if a.jsonl and not (a.solver or a.blazing):
        cli.error("--jsonl requires --solver or --blazing")
    if a.list:
        for row in rows:
            print(row["id"], *row["expected"])
        return 0
    if a.verify:
        print(f"Verified corpus, {len(rows)} cases selected")
        return 0
    if not math.isfinite(a.timeout) or a.timeout <= 0:
        cli.error("timeout must be positive and finite")
    tool = " ".join(a.solver or a.blazing or [])
    if "{input}" not in tool:
        cli.error("tool command must include {input}")
    if a.checker is not None:
        if not all(
            s in " ".join(a.checker) for s in ("{proof}", "{input}")
        ) or "{proof}" not in " ".join(a.solver):
            cli.error("solver and checker must each include {proof} and {input}")
        if any(r["suite"] not in SINGLE for r in rows):
            cli.error(
                "proof checking requires single-query cases (--suite parser --suite nary --suite lexical --suite unicode --suite names)"
            )
    elif "{proof}" in tool:
        cli.error("use --checker with {proof}")
    try:
        log = a.jsonl.open("x", encoding="utf-8") if a.jsonl else None
    except OSError as exc:
        cli.error(str(exc))
    passed = 0
    try:
        for row in rows:
            result = run_case(row, a)
            if log:
                print(json.dumps(result), file=log, flush=True)
            if result["status"] == "pass":
                passed += 1
            else:
                print(row["id"], result["status"], file=sys.stderr)
                if result["status"] in (
                    "input-changed",
                    "solver-io-error",
                    "parser-io-error",
                    "checker-io-error",
                ):
                    break
    finally:
        if log:
            log.close()
    print(f"{passed}/{len(rows)} passed")
    return int(passed != len(rows))


if __name__ == "__main__":
    sys.exit(main())
