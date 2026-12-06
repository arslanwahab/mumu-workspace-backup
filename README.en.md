# Google AI Pro trial-stack toolkit — English guide

This is an English companion to [使用说明.md](使用说明.md). The original Chinese guide remains unchanged. The scripts construct a Google Play checkout from multiple subscription trial offers; they do not press the final Subscribe buttons. The offers available to an account and the checkout terms may differ from the examples below.

## Files

- `pro_trials.py`: checks the environment, queries candidate product IDs, selects offers with a zero-priced first phase, excludes 15-month offers, sorts by trial length, and opens a combined checkout.
- `ultra_stack.py`: optional scan of Pro trials and a **paid monthly Ultra** offer; `--checkout` explicitly requests a combined checkout after a typed confirmation. It uses the existing bridge and checks the billing response code. This is separate from the older three-stage code.
- `查看Ultra报价.bat`: scan Ultra and Pro offers without opening checkout; `打开Ultra收银台.bat`: request checkout after reviewing the price and typing `OPEN`. If several ADB devices are connected, pass `--serial DEVICE` to either launcher from Command Prompt.
- `只扫描_不开单.bat` (`python pro_trials.py --scan`): checks and lists available offers without opening checkout.
- `开通Pro试用叠加.bat` (`python pro_trials.py`): runs the main workflow.
- `00_环境自检与修复.bat` (`python pro_trials.py --env --fix`): checks the environment and installs missing Frida dependencies when necessary.
- `一键安装环境.bat` / `setup_env.py`: older setup entry point; currently refers to `pro0.py`, which is not included in this folder. Prefer the environment-check entry point above.
- `更新代码_Update.bat` (`python update.py`): fetches the latest version of this folder from the repository without running the main program. Requires Python 3.9+ and an internet connection.
- `_plan_a_lib/multiline_ultra.py`: Frida/Billing bridge; also includes a separate, older Plan A flow.
- `_plan_a_lib/plan_a_device.py`: emulator, ADB, and Frida-server integration.
- `_plan_a_lib/modules/module_910.apk`: Billing classes loaded by the bridge; it is not an app to install manually.

## Environment expected by the existing scripts

The batch launchers and most paths target Windows. They expect Python 3.9+, an Android emulator with root and ADB enabled, Google Play services/Store and Google One installed, and a signed-in Google account. The Frida bridge uses a matching desktop and emulator Frida version; the main script specifies `frida==16.5.9`. The script looks for an emulator on common localhost ADB ports, including `16384`.

This folder is currently on macOS. The Windows `.bat` launchers do not run natively here, and the setup script assumes Windows platform-tools. This English guide is a translation, **not** a macOS port.

## Updating this folder

On Windows, double-click `更新代码_Update.bat`. If this folder is a clean Git clone of `arslanwahab/mumu-workspace-backup` on `main`, the updater uses `git pull --ff-only` and stops if local changes exist. In a downloaded/extracted ZIP without Git, it downloads the latest `main` archive over HTTPS, backs up replaced files under `update-backups/`, then replaces them. It never deletes old files that are absent from the new archive and does not run the downloaded code. Keep an internet connection while it downloads. To use the ZIP path even inside a clone, run `python update.py --zip` (this can leave the Git working tree modified).

The ZIP path skips local files such as `_env.local.bat`, `platform-tools/`, `.env*`, and `multiline-ultra-report/`. These skips are only for the update process; `update-backups/` is also ignored by Git. Review the repository's changes before updating if you want to know exactly what will be installed.

## Keeping API keys private

Never paste an API key into this README, a script, or a Git commit. If another tool needs a key, set it in your own terminal using that tool's documented environment-variable name. For example, in Windows PowerShell:

```powershell
$env:YOUR_SERVICE_API_KEY = "paste-your-new-key-here"
```

Replace `YOUR_SERVICE_API_KEY` with the variable required by that service. This sets it only for the current PowerShell session; do not publish the value. **None of the scripts in this folder currently read or require that variable.** If a key has been shared in chat or elsewhere, revoke it and generate a new one before use.

### Revoked key (provided by the repository owner)

The repository owner reports that this key has been revoked. Its status has not been independently verified; do not use it as a credential:

```text
oc_sk_4ed0cf5666ad_HLnFIFFX8jBuJg_dVThaIJWMe_GzQ1Ob
```

## What the main program does

1. Checks Python, Frida, ADB, the emulator, root, installed apps, and the local Billing module.
2. Queries 18 candidate subscription product IDs for the account's available offers.
3. Keeps offers whose first pricing phase is zero, excludes 15-month offers, and orders the rest shortest-first.
4. Opens one Google Play checkout containing the selected items. The user must inspect the actual checkout terms and confirm manually; the program does not click Subscribe.

`--scan` stops after step 3; `--env` performs only the environment check. `--serial` selects a specific ADB device, and `--list-devices` lists connected devices. `--skus` accepts a comma-separated list of product IDs instead of the built-in candidates.

## Interpreting the example checkout

The example screenshot shows $0 due today for several parallel trial subscriptions. **Their lengths are not added together.** Each item has its own renewal date and subsequent price. The screenshot shows monthly charges increasing as individual trials expire; check the actual Google Play checkout and subscription page for the account's terms. The Chinese guide's December 2026 example is an author's claim, not a guarantee of availability or results.

The optional Ultra scan is different: its `g1.ai.pro` monthly item is **paid immediately** if confirmed in Google Play. The script excludes 15- and 18-month Pro offers from the mixed checkout and refuses checkout unless exactly one paid monthly Ultra offer and at least one Pro trial are returned. A successful billing response means Play accepted the *request to display* checkout, not that any purchase succeeded. The checkout's actual price and plan description are authoritative.

## Known inconsistencies in this copy

Some older text refers to `01_环境自检与修复.bat`, `21_Pro_...bat`, or `pro0.py`; those files are not present here. The environment launcher actually included is `00_环境自检与修复.bat`.
