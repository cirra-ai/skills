#!/usr/bin/env bash
set -euo pipefail

# Run the cirra-ai-sf plugin's `claude plugin eval` cases.
#
# The cases live in evals/cirra-ai-sf/, outside the plugin folder, so the
# plugin that users install, and that the Claude plugin directory scans, does
# not carry them. `claude plugin eval` reads cases only from a directory below
# the plugin, so this script copies the plugin to evals/.build/cirra-ai-sf/,
# puts the cases in that copy's evals/ folder, and runs the eval on the copy.
#
# Each run writes aggregate-result.json and report.html to
# evals/cirra-ai-sf/results/<UTC timestamp>/. Git ignores evals/.build/ and
# the results folders.
#
# Usage (every `claude plugin eval` option passes through):
#   scripts/run-plugin-evals.sh --case bulk-update-field-not-editable --runs 1 --ablation none --no-publish

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
plugin_src="$repo_root/plugins/cirra-ai-sf"
cases_src="$repo_root/evals/cirra-ai-sf"
build="$repo_root/evals/.build/cirra-ai-sf"
results="$cases_src/results/$(date -u +%Y%m%dT%H%M%SZ)"

rm -rf "$build"
mkdir -p "$(dirname "$build")" "$results"
cp -R "$plugin_src" "$build"
cp -R "$cases_src" "$build/evals"
rm -rf "$build/evals/results"

claude plugin eval "$build" --output-dir "$results" --report "$results/report.html" "$@"
