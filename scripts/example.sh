#!/usr/bin/env bash
# Replays one recorded conversation (Sonnet as agent, task t09: two returns from one order) against
# a fresh CAP service and prints the transcript with the grading. No LLM is called.
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(mktemp -d)
sase measure --models sonnet --runs 1 --only t09_two_returns --out "$out" > /dev/null
sase show sonnet t09_two_returns 0 --results "$out"
rm -rf "$out"
