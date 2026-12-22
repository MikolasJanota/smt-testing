# SMT-LIB corner cases

166 small, standalone SMT-LIB inputs for testing parsers, solvers and proof
pipelines. Each file can be passed directly to a tool. [cases.json](cases.json)
contains the expected responses, a short description and the SHA-256 of each
input. The corpus works independently of Primo and the optional Python runner.

| Suite | QF_UF | QF_LRA | What it tests |
| --- | ---: | ---: | --- |
| [parser](cases/parser) | 16 | 18 | Quoted symbols, comments, shadowing, simultaneous let bindings, definitions and decimals |
| [nary](cases/nary) | 40 | 68 | Three and four arguments, including implication, xor, equality, distinct, chained comparisons, subtraction and division |
| [incremental](cases/incremental) | 5 | 3 | Ordered answers across scopes and temporary assumptions |
| [syntax](cases/syntax) | 8 | 0 | Malformed commands, bindings, delimiters and tokens |
| [typing](cases/typing) | 4 | 4 | Scope, arity, sort mismatches and Boolean arguments in arithmetic |

The first two suites contain 71 SAT and 71 UNSAT cases. The incremental
suite has several queries per file. The last two suites deliberately omit
`check-sat`. They require a diagnostic for an invalid command.

## Run

Use Python 3.11 with the standard library. Run from the repository root.

```sh
python3 run.py --verify
python3 -m unittest
python3 run.py --list --suite incremental
python3 run.py --case incremental/QF_UF/assumption-lifetime --solver 'z3 {input}'
python3 run.py --allow-success --solver 'z3 smtlib2_compliant=true {input}' --jsonl strict.jsonl
python3 run.py --solver 'primo --quiet {input}' --suite parser --suite nary
```

Repeat `--suite` to select a union. Narrow it with `--logic` or an exact
`--case` ID. The runner verifies the full corpus before filtering. It splits
each command into arguments using shell quoting, substitutes file paths and
runs it without a shell. Each file gets a fresh process. The default
`--timeout 10` applies in seconds to each invocation.

* Valid cases require exit 0 and exactly the expected answer lines on stdout
  in order, ignoring blank lines and surrounding whitespace. `--allow-success`
  also ignores standalone `success` acknowledgments. Extra answers, `unknown`
  and `unsupported` fail.
* Rejection cases require exit 0, 1 or 2 and a line starting with `(error`,
  `parse error`, `syntax error` or `type error` on either stream. Answers,
  crashes and timeouts fail. This checks for an explicit rejection. Inspect
  the diagnostic to confirm its cause, especially with a new tool.
* `--jsonl` creates a new file with one record per attempted case, including
  its ID, input hash, expected answers, status and up to 1024 characters per
  captured stream. Tool launch errors and input changes stop the run.
  Exit codes are 0 for all passed, 1 for a failed run and 2 for a usage or
  manifest error.

## Check Alethe proofs

```sh
python3 run.py --logic QF_LRA --suite parser --suite nary \
  --solver 'primo --quiet --export-alethe {proof} {input}' \
  --checker 'carcara check --expand-let-bindings --allow-int-real-subtyping --apply-function-defs {proof} {input}' \
  --jsonl proofs.jsonl
```

Proof mode accepts only single-query suites. The solver and checker receive
the same original input path. The runner checks its hash after each stage.
SAT requires the proof path to remain absent. UNSAT requires a nonempty
proof and checker exit 0 with exactly `valid` on stdout. The proof hash is
recorded and the temporary directory is removed after each case. This mode
does not validate SAT models.

## Reference run

SLURM job 586333 verified all inputs and passed 11 runner tests. It exercised
the commands above, plus full runs with `--solver 'primo --quiet {input}'`
and `--solver 'z3 {input}'` without filters. The combined job returned
nonzero because the two default runs had the differences below.

| Tool | Passed | Observations |
| --- | ---: | --- |
| Z3 5.1.0, smtlib2_compliant=true with --allow-success | 166/166 | Both Boolean sort errors diagnosed |
| Z3 5.1.0, default | 164/166 | Silent exit 0 on [boolean-addend](cases/typing/QF_LRA/boolean-addend.smt2) and [branch-sort](cases/typing/QF_LRA/branch-sort.smt2) |
| Primo 0.2.0, 7c1040e8 | 165/166 | [assumption-lifetime](cases/incremental/QF_UF/assumption-lifetime.smt2) reported unsupported for check-sat-assuming |
| Same Primo with Carcara 1.1.0, 819f309, single-query LRA | 86/86 | 43 valid UNSAT proofs and 43 SAT runs without proof output |

The SHA-256 of the tested manifest is
`a3fc3b5d06b259c79bfcaeeecde4204014d72f26371b1cf59109275cfb6d5e1f`.

## Reuse and contribution

The parser and nary files were exported from
[Primo's qualification cases](https://github.com/MikolasJanota/primo/blob/01c8d2b3fb8cef49d1031ea24d9deb47062acb08/scripts/qualification/source_prefix/check_nary.py).
All 142 hashes match the archived inputs recorded in Primo's
`docs/evidence/data/parser-corners-results.jsonl.gz`. The incremental and
rejection cases were written for this repository. See [MIT license](LICENSE).

To add a case, save a minimal input at `cases/SUITE/LOGIC/slug.smt2` and
add a manifest entry with ID `SUITE/LOGIC/slug`. Use lowercase letters,
digits and hyphens for the slug. Explain the feature in `description`.
Set `expected` to an array of ordered answers or `["reject"]` for a negative
case. Compute `sha256` with `sha256sum` on the file itself. Preserve exact
bytes, including CRLF where present. Run the integrity check and test the new
case with a solver. Keep tool-specific differences in the results.
