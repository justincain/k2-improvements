#!/bin/sh
set -eu

root=$(git rev-parse --show-toplevel)
cd "$root"
scanner=${GITLEAKS_BIN:-gitleaks}
if [ -z "${GITLEAKS_BIN:-}" ]; then
    local_scanner=$(git rev-parse --path-format=absolute --git-common-dir)/k2-tools/gitleaks
    if [ -x "$local_scanner" ]; then
        scanner=$local_scanner
    fi
fi
if ! command -v "$scanner" >/dev/null 2>&1; then
    echo "Gitleaks is required for the private-data check. See CONTRIBUTING.md." >&2
    exit 2
fi

head=$(git rev-parse --verify --end-of-options "${2:-HEAD}^{commit}")
if [ "${1:-}" = "--history" ]; then
    scan_range=$head
elif [ "${1:-}" = "--staged" ]; then
    scan_range=
else
    base=$(git rev-parse --verify --end-of-options "${1:-origin/main}^{commit}")
    scan_range="$base..$head"
fi

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT HUP INT TERM
status=0
if [ -n "$scan_range" ]; then
    "$scanner" git --config .gitleaks.toml --log-opts="$scan_range" \
        --redact=100 --no-banner --report-format=json --report-path="$work/report.json" \
        --max-archive-depth=2 --max-decode-depth=2 --exit-code=3 . >"$work/scanner.log" 2>&1 || status=$?
else
    "$scanner" git --config .gitleaks.toml --staged \
        --redact=100 --no-banner --report-format=json --report-path="$work/report.json" \
        --max-archive-depth=2 --max-decode-depth=2 --exit-code=3 . >"$work/scanner.log" 2>&1 || status=$?
fi

case "$status" in
    0) echo "Private-data check passed." ;;
    3)
        python3 - "$work/report.json" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as report:
    findings = json.load(report)
locations = {(str(item["File"]), int(item["StartLine"]), str(item["RuleID"])) for item in findings}
for path, line, rule in sorted(locations):
    # JSON encoding prevents a filename from injecting terminal or workflow commands.
    print(f"Review {json.dumps(path)} at line {line} ({rule})")
print(f"Private-data check blocked {len(locations)} location(s).")
PY
        exit 1
        ;;
    *) echo "Private-data scanner failed. Check Gitleaks and repository configuration locally." >&2; exit 2 ;;
esac
