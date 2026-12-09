# Testing

Run the offline suite for development on your workstation or in CI. Routine documentation, tooling, and installer changes can be verified without running the printer. Add a supervised hardware check when acceptance depends on how the machine actually behaves.

## Run offline checks

From the checkout root, use Python 3.11 for a local setup that matches one CI job.

```sh
python3.11 -m venv /tmp/k2-test-venv
/tmp/k2-test-venv/bin/python -m pip install Jinja2==3.1.6 numpy==2.2.1
/tmp/k2-test-venv/bin/python scripts/run_tests.py
```

For a focused change, run the relevant suite first. For example, to test print-start behavior:

```sh
/tmp/k2-test-venv/bin/python -m unittest discover -s features/macros/start_print -p 'test_*.py'
```

With ShellCheck installed, run the same shell check as CI:

```sh
git ls-files -z -- '*.sh' '*.init' 'features/better-init/bin/*' scripts/delete-camera scripts/moonraker-api |
  xargs -0 shellcheck -S error --
```

The [Installer tests workflow](.github/workflows/installer-tests.yml) runs ShellCheck and the Python suites on Python 3.9 and 3.11. The [private-data workflow](.github/workflows/private-data.yml) checks publication separately.

## Choose verification by behavior

| Change | Verification |
| --- | --- |
| Documentation, scaffolding, or CI | Check commands and links, inspect the diff, and verify relevant CI. |
| Installer, OTA, or configuration logic | Use temporary files and mocked commands. Cover applicable model and probe branches, preserved settings, and failure or retry behavior. Existing examples include [OTA review](installer/test_ota_review.py) and [installer failure safety](installer/test_installer_failure_safety.py). |
| Klipper macros or probe dispatch | Add or update focused regression coverage for changed inputs, branches, and generated command order. See the [START_PRINT tests](features/macros/start_print/test_start_print.py). |
| A claim about a specific Creality firmware release | Compare the relevant stock files with the target firmware image when available. Record the version and what was inspected. Live firmware behavior remains a separate check. |
| Physical motion, heat, extrusion, probing accuracy, camera detection, or recovery dependent on hardware | Do the offline work first. Record the specific hardware criterion to verify on an idle printer with a backup and a rollback path. Use a short supervised check matched to the behavior. |

Record what ran, what passed, and what remains pending in the PR and issue. Use `Refs #N` when hardware acceptance remains open after merge. Close that issue when the agreed hardware criteria have evidence.
