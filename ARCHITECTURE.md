# Architecture

K2 Improvements is an on-printer shell installer for rooted Creality K2 Plus and K2 Pro printers. It installs and updates components that run under Klipper, Moonraker, and Fluidd. See [validated firmware](README.md#validated-firmware) for the current compatibility claims.

## Entry points and ownership

| Area | Entry point | Responsibility |
| --- | --- | --- |
| Bootstrap | [bootstrap.sh](bootstrap.sh), [bootstrap/](bootstrap/) | Prepare persistent root storage and prerequisites, obtain the installer checkout, and optionally open the menu. |
| Installer | [menu.sh](menu.sh), [installer/detect/](installer/detect/), [installer/menus/](installer/menus/) | Detect the model, firmware, probe, and installed features. Serialize menu sessions and dispatch setup, updates, and recovery. |
| Guided setup | [Stock PR Touch](installer/menus/install_no_carto.sh), [Cartographer](installer/menus/install_all.sh) | Install the shared base and apply the configuration for the chosen probe. Cartographer setup adds its probe support and related cleanup. |
| Components and extras | [features/](features/), [installer/extras/](installer/extras/) | Own component installers, runtime scripts, configs, and optional workflows. The menu selects and coordinates them. |
| Print runtime | [features/macros/](features/macros/), [features/cartographer/](features/cartographer/) | Provide the Klipper macros and probe integration used during printer operation. The slicer sends the print-start parameters described in the [START_PRINT guide](features/macros/start_print/README.md). |
| Updates and recovery | [installer/menus/update.sh](installer/menus/update.sh), [installer/menus/ota_review.sh](installer/menus/ota_review.sh), [installer/migrations/](installer/migrations/) | Compare installed components and firmware, review saved settings, apply selected repairs, and verify the recovered setup. |

## Runtime and persistent state

The persistent installer checkout normally lives at `/mnt/UDISK/root/k2-improvements`. Installer update state and pre-OTA archives live under `/mnt/UDISK/root/.k2-improvements/installer-state/updater/`. The printer loads managed macro includes through `config/custom/main.cfg` in its Klipper configuration directory. The macro installer preserves existing user values in `config/custom/overrides.cfg`. Creality's active `printer.cfg` supplies native calibration and `SAVE_CONFIG` values. See the [macro bundle](features/macros/README.md) and [OTA recovery guide](INSTALL.md#recover-after-a-firmware-ota) for details.

The slicer and touchscreen are separate entry points. Trace a print-start or calibration change through the actual caller, the active stock or custom macro, and any saved values it reads or writes. Model, firmware, and probe detection determine which branches execute. A result on one setup only establishes behavior for that setup.

## Change boundaries

- Keep reusable component logic with the feature. Put menu selection, status, and workflow coordination in the installer.
- Preserve operator settings when replacing managed files. For changes to updates or recovery, check a fresh installation, an existing setup with saved settings, and a failed or interrupted repair where relevant.
- Record the installed and target revisions for firmware or upstream changes. Preserve the upstream component history and re-evaluate local patches against the target stock files.
- Use the existing guarded restart and recovery paths. Review the [installation and recovery guide](INSTALL.md) before changing any path that restarts services or can remove printer state.
