# Contributing

Use this workflow for bug fixes, features, maintenance, and documentation. [Agent instructions](AGENTS.md) apply the same workflow to AI-assisted changes. See [Architecture](ARCHITECTURE.md) to find the owning component and [Testing](TESTING.md) to choose verification.

## Issue, branch, and commits

1. Reuse or open a GitHub issue before editing. Describe the problem, expected behavior, impact, and testable acceptance criteria. For a printer report, add the model, firmware, probe, installed mod revision, and relevant slicer context. Update the issue as the diagnosis and approach become clear.
2. Branch from the current target branch. Use `fix/<topic>-<issue>`, `feat/<topic>-<issue>`, `docs/<topic>-<issue>`, or `chore/<topic>-<issue>`. Keep an upstream sync on its own branch, with the base revision and target tag recorded.
3. Use a conventional commit such as `fix(start-print): preserve saved mesh selection` and add a `Refs #42` footer. Review the full outgoing diff and follow the publication checks below.

## Review, merge, and verify

1. Open a PR with the issue, change, verification evidence, and any printer impact or rollback. Review the normal entry points and existing setups affected by the change. Use `Closes #42` when merging satisfies the issue. Use `Refs #42` when hardware validation or other follow-up remains.
2. Once review is complete and checks pass, squash merge fork changes. Verify the merged commit, relevant checks on the target branch, and issue status. Check off acceptance criteria against specific evidence.
3. Merge and printer deployment are separate steps. Use offline checks for day-to-day development. For work that changes physically observable behavior, stage validation on an idle printer with the owner's coordination, a backup, and a rollback procedure. Keep alpha features opt-in.

## Keep personal configuration out of Git

Use placeholders for personal IP addresses, tailnet hostnames, home paths, keys, tokens, and passwords. Review Git diffs and issue or PR attachments locally. Keep printer backups and live configuration outside the checkout.

Install Gitleaks 8.30.1, then enable this repository's pre-push hook with `git config --local core.hooksPath .githooks`. Review any existing hook setup before replacing it. Run `scripts/check-private-data.sh --staged` before a commit. The pre-push hook scans outgoing commits, including secrets added and removed in the same series. GitHub Actions also checks pull requests and updates to `main`. Reports show filenames, line numbers, and rule names.

The local check runs before publication. GitHub Actions starts after GitHub receives the commits.
