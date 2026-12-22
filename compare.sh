#!/bin/sh
# Run from the repository root with all five executables on PATH.
set -eu
out=${1:?Usage: sh compare.sh NEW_RESULTS_DIRECTORY}
suite=${2:-}
mkdir -- "$out"
python3 run.py --verify
rc=0
compare() {
    name=$1
    cmd=$2
    shift 2
    printf '%s  %s\n' "$name" "$cmd"
    if [ -n "$suite" ]; then set -- "$@" --suite "$suite"; fi
    python3 run.py --solver "$cmd {input}" --jsonl "$out/$name.jsonl" "$@" || rc=1
}
compare cvc5 'cvc5 --incremental'
compare cvc5-strict 'cvc5 --incremental --strict-parsing'
compare cvc5-lenient 'cvc5 --incremental --parsing-mode=lenient'
compare opensmt opensmt
compare yices 'yices-smt2 --incremental'
compare z3 z3
compare z3-compliant 'z3 smtlib2_compliant=true' --allow-success
compare primo 'primo --quiet'
exit "$rc"
