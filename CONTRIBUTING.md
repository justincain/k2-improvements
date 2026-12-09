# Contributing

## Development workflow

Issue → branch → commits → pull request → CI → squash merge → supervised printer validation.

1. Open an issue with the problem, proposed approach, and acceptance criteria. Record the printer model, firmware version, probe, and relevant mod revision for hardware reports.
2. Create a branch from the current development base. Use names such as `fix/chute-alert-42`, `feat/feature-name-42`, or `chore/firmware-review-42`.
3. Reference the issue with `Refs #42` in commits. Use `Closes #42` in the pull request when merging will satisfy the issue. Keep hardware-validation issues open until the printer test passes.
4. Open a pull request with the scope, tests, printer impact, and rollback steps. Use the existing Installer tests workflow. Squash merge local changes once reviewed and verified.
5. Review upstream updates on a separate branch. Record the installed revision and target tag. Compare changes to local macros and reapply patches against the new stock files where applicable.

## Printer validation

Run the relevant offline checks first. Record template checks, tests against a firmware image, and physical tests as separate results. For changes that affect motion, heating, or filament handling, deploy while the printer is idle, keep a rollback copy, and verify behavior on a short supervised print. Alpha features stay opt-in until the physical acceptance criteria pass.

## Keep personal configuration out of Git

Use placeholders for personal IP addresses, tailnet hostnames, home paths,
keys, tokens, and passwords. Review Git diffs and issue attachments locally.
Keep printer backups and live configuration outside the checkout.

Install Gitleaks 8.30.1, then enable this repository's pre-push hook with
`git config --local core.hooksPath .githooks`. Review any existing hook setup
before replacing it. Run `scripts/check-private-data.sh --staged` before a
commit. The pre-push hook scans outgoing commits, including secrets added and
removed in the same series. GitHub Actions also checks pull requests and
updates to main. Reports show filenames, line numbers, and rule names.

A scan complements review. GitHub Actions starts after the commits have
already reached GitHub, so run the local check for any public push.
