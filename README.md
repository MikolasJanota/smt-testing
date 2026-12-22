# SMT-LIB corner cases

192 default cases and four optional byte sequences in standalone SMT-LIB files for testing parsers, solvers and proof
pipelines. Each file can be passed directly to a tool. [cases.json](cases.json)
contains the expected responses, a short description and the SHA-256 of each
input. The corpus works independently of Primo and the optional Python runner.

| Suite | QF_UF | QF_LRA | What it tests |
| --- | ---: | ---: | --- |
| [parser](cases/parser) | 16 | 18 | Quoted symbols, comments, shadowing, simultaneous let bindings, definitions and decimals |
| [nary](cases/nary) | 40 | 68 | Three and four arguments, including implication, xor, equality, distinct, chained comparisons, subtraction and division |
| [lexical](cases/lexical) | 6 | 0 | Paired LF and CRLF endings, plain and doubled quotes, spaces and newlines inside quoted symbols |
| [unicode](cases/unicode) | 12 | 0 | Comments, quoted names, metadata, adjacent delimiters and distinct accent spellings |
| [unicode-invalid](cases/unicode-invalid) | 8 | 0 | Non-ASCII bare names, keywords, numerals and separators |
| [incremental](cases/incremental) | 5 | 3 | Ordered answers across scopes and temporary assumptions |
| [syntax](cases/syntax) | 8 | 0 | Malformed commands, bindings, delimiters and tokens |
| [typing](cases/typing) | 4 | 4 | Scope, arity, sort mismatches and Boolean arguments in arithmetic |

The first two suites contain 71 SAT and 71 UNSAT cases. The six lexical controls are SAT. The incremental
suite has several queries per file. Rejection cases deliberately omit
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
  `parse error`, `syntax error` or `type error` on either stream. A location prefix such as `At line 2:` is also accepted for parse, syntax and type errors. Answers,
  crashes and timeouts fail. This checks for an explicit rejection. Inspect
  the diagnostic to confirm its cause, especially with a new tool.
* `--jsonl` creates a new file with one record per attempted case, including
  its ID, input hash, expected answers, status and up to 1024 characters per
  captured stream. Tool launch errors and input changes stop the run.
  Exit codes are 0 for all passed, 1 for a failed run and 2 for a usage or
  manifest error.

## Unicode and encodings

[SMT-LIB 2.7 §3.1](https://smt-lib.org/papers/smt-lib-reference-v2.7-r2026-09-09.pdf#page=22)
allows Unicode in comments, quoted symbols and string literals.
Bare names and keywords use an ASCII alphabet. Only space, tab, LF and CR
separate tokens as whitespace. A comment ends on LF or CR, even when it
contains U+2028. Both Unicode suites use valid UTF-8. The metadata examples
use `set-info` in QF_UF and exercise the generic lexer. The
[Unicode Strings theory](https://smt-lib.org/theories-UnicodeStrings.shtml)
has separate rules for string constants.

```sh
python3 run.py --suite unicode --suite unicode-invalid --solver 'cvc5 --incremental --strict-parsing {input}'
sh compare.sh probes utf8-invalid
```

The optional [utf8-invalid](cases/utf8-invalid) suite contains a stray
continuation byte, an overlong encoding, a surrogate encoding and an
incomplete sequence in metadata. The runner verifies the encoding of all
three suites. Only explicit suite or case selection runs these four probes.
Their rejection expectation assumes a strict UTF-8 input policy. The
standard permits other encodings, so [probe results](docs/utf8-probes.csv)
are separate from the default totals.

cvc5 and Yices diagnosed all four probes, but gave the same diagnostics for
valid non-ASCII metadata. These observations cannot establish UTF-8 validation.
Primo, OpenSMT and both Z3 modes gave no rejection diagnostic. The blazing
driver reported success on all four.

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

## Compare tools

Run `sh compare.sh results` with all five solvers on PATH. The directory must
be new. Each configuration writes a JSONL file and differences produce a
nonzero exit. Both cvc5 and Yices run with incremental support enabled.
The other cvc5 options select the parsing mode.

SLURM job 586488 passed 15 runner tests and produced these
[per-case results](docs/results.csv). See the [run log](docs/run-log.json)
for versions, revisions and commands.

| Solver | Parser /34 | N-ary /108 | Lexical /6 | Incremental /8 | Syntax /8 | Typing /8 | Unicode /20 | Total /192 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| cvc5 1.3.4 default | 34 | 108 | 6 | 8 | 8 | 8 | 18 | 190 |
| cvc5 strict | 34 | 108 | 6 | 8 | 8 | 8 | 18 | 190 |
| cvc5 lenient | 34 | 108 | 6 | 8 | 8 | 8 | 18 | 190 |
| OpenSMT 2.9.2 | 0 | 0 | 4 | 7 | 8 | 8 | 20 | 47 |
| Yices 2.7.0 | 0 | 108 | 5 | 8 | 8 | 8 | 18 | 155 |
| Z3 5.1.0 default | 34 | 108 | 6 | 8 | 8 | 6 | 20 | 190 |
| Z3 compliant | 34 | 108 | 6 | 8 | 8 | 8 | 20 | 192 |
| Primo 0.2.0 (7c1040e8) | 34 | 108 | 6 | 7 | 8 | 8 | 20 | 191 |

The Unicode column combines the 12 positive and eight negative UTF-8 cases.
All nine configurations rejected all eight negative inputs.

* cvc5 in all three modes and Yices rejected both valid metadata strings
  ([Czech text](cases/unicode/QF_UF/metadata.smt2) and
  [emoji](cases/unicode/QF_UF/adjacent.smt2)). cvc5 reported a non-printable
  character and Yices reported a missing string terminator.
* OpenSMT stopped at the first carriage return in all 142 parser and nary
  inputs. Those runs tell us nothing about its handling of the later terms.
  The three additional failures were [CRLF](cases/lexical/QF_UF/crlf.smt2),
  [doubled quotes](cases/lexical/QF_UF/doubled-quote.smt2) and
  [check-sat-assuming](cases/incremental/QF_UF/assumption-lifetime.smt2).
  All three produced syntax errors.
* Yices reported a syntax error at the doubled quote in the shared metadata
  of all 34 parser cases and in the standalone doubled-quote case.
* Z3 default exited silently on [boolean-addend](cases/typing/QF_LRA/boolean-addend.smt2)
  and [branch-sort](cases/typing/QF_LRA/branch-sort.smt2).
  `smtlib2_compliant=true` diagnosed both sort errors.
* Primo reported `unsupported` for `check-sat-assuming`.

No run returned an opposite SAT/UNSAT answer, crashed or timed out.
In the earlier proof run (SLURM 586333, corpus revision 5420e29), Primo
and Carcara 1.1.0 (819f309) passed the same 86 LRA parser and nary cases
shown in the proof command above. Carcara validated 43 UNSAT proofs and
the 43 SAT runs emitted no proof.

## Syntax only

The [blazing-smtlib example driver](https://github.com/onderjan/blazing-smtlib/blob/42b45c20b0045495a40b9eaf0a717e0f1c976bed/rust/examples/check_syntax.rs)
passed **192/192** in job 586488. It accepted 176 syntactically valid inputs,
including all eight typing cases. It rejected all 16 malformed
inputs. This test covers syntax only. It makes no solver queries.

The optional driver can be built with Rust 1.98.0 in a separate checkout.
The commands below use the unmodified library and example directly.

```sh
git clone https://github.com/onderjan/blazing-smtlib.git ../blazing-smtlib
(
  cd ../blazing-smtlib
  git checkout --detach 42b45c20b0045495a40b9eaf0a717e0f1c976bed
  rustc --edition 2024 --crate-type lib --crate-name blazing_smtlib rust/src/lib.rs
  rustc --edition 2024 --extern blazing_smtlib=libblazing_smtlib.rlib rust/examples/check_syntax.rs
)
python3 run.py --blazing '../blazing-smtlib/check_syntax {input}' --jsonl syntax.jsonl
```

The adapter checks both the exit status and the driver's diagnostic.
I/O errors and version errors cannot count as successful syntax rejections.
The JSONL expected values in this mode are `accept` and `reject`.

## Reuse and contribution

The parser and nary files were exported from
[Primo's qualification cases](https://github.com/MikolasJanota/primo/blob/01c8d2b3fb8cef49d1031ea24d9deb47062acb08/scripts/qualification/source_prefix/check_nary.py).
All 142 hashes match the archived inputs recorded in Primo's
`docs/evidence/data/parser-corners-results.jsonl.gz`. The Unicode, encoding, lexical, incremental and
rejection cases were written for this repository. See [MIT license](LICENSE).

To add a case, save a minimal input at `cases/SUITE/LOGIC/slug.smt2` and
add a manifest entry with ID `SUITE/LOGIC/slug`. Use lowercase letters,
digits and hyphens for the slug. Explain the feature in `description`.
Set `expected` to an array of ordered answers or `["reject"]` for a negative
case. Compute `sha256` with `sha256sum` on the file itself. Preserve exact
bytes, including CRLF where present. Run the integrity check and test the new
case with a solver. Keep tool-specific differences in the results.
