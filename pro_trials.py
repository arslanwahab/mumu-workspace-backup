# -*- coding: utf-8 -*-
"""
Pro 试用叠加开通工具
--------------------------------------------------
1. 环境自检（Python / adb / frida / 设备 / root / Google One / Play 商店 / 计费模块）
2. 环境不全时自动修复（装 frida、下发 frida-server、写 _env.local.bat）
3. 扫描所有已知的 Google AI Pro 免费试用 SKU（自动剔除 15 个月档）
4. 按试用时长排序（短的在前，长的在后）
5. 一次性塞进同一个 Play 收银台，点订阅即可全部叠加

用法：
    python pro_trials.py                    # 环境自检 + 扫描 + 拉起收银台
    python pro_trials.py --scan             # 只扫描，不拉起
    python pro_trials.py --env              # 只做环境自检与修复
    python pro_trials.py --serial 127.0.0.1:16448
    python pro_trials.py --list-devices
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path


# ---------------------------------------------------------------------------
# 候选 SKU 清单
# ---------------------------------------------------------------------------
# 「15 个月」的 Pro 试用已知会失败（拉起时被 Play 拒绝），直接不进候选。
# 如果某个 SKU 查出来的时长正好是 15 个月，scan 阶段还会再剔一次。
EXCLUDED_MONTHS = 15.0

CANDIDATE_SKUS = [
    "g1.2tb.ai.18months_eft",
    "g1.2tb.ai.12months_eft",
    "g1.2tb.ai.9months_eft",
    "g1.2tb.ai.6months_eft",
    "g1.2tb.ai.4months_eft",
    "g1.2tb.ai.3months_eft",
    "g1.2tb.ai.2months_eft",
    "g1.2tb.ai.1month_eft",
    "g1.2tb.ai.subs_variant",
    "g1.5tb.ai.12months_eft",
    "g1.5tb.ai.6months_eft",
    "g1.30tb.ai.12months_eft",
    "g1.play.2tb.ai",
    "g1.play.2tb.ai.student",
    "g1.play.ai",
    "g1.ai.2tb.12months_eft",
    "g1.ai.5tb.12months_eft",
    "g1.gemini.2tb.12months_eft",
]

HERE = Path(__file__).resolve().parent
LIB_DIR = HERE / "_plan_a_lib"
MODULE_APK = LIB_DIR / "modules" / "module_910.apk"
REQUIRED_FRIDA = "16.5.9"

ADB_CANDIDATES = [
    str(HERE / "platform-tools" / "adb.exe"),
    r"C:\platform-tools\adb.exe",
    r"C:\adb\adb.exe",
    r"D:\platform-tools\adb.exe",
    r"D:\adb\adb.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"),
    os.path.expandvars(r"%USERPROFILE%\AppData\Local\Android\Sdk\platform-tools\adb.exe"),
    r"C:\Program Files\Netease\MuMu\nx_device\12.0\shell\adb.exe",
    r"D:\Program Files\Netease\MuMu\nx_device\12.0\shell\adb.exe",
    r"C:\Program Files\Netease\MuMuPlayer-12.0\shell\adb.exe",
    r"D:\Program Files\Netease\MuMuPlayer-12.0\shell\adb.exe",
    r"C:\Program Files\LDPlayer\LDPlayer9\adb.exe",
    r"D:\Program Files\LDPlayer\LDPlayer9\adb.exe",
    r"C:\Program Files\BlueStacks_nxt\HD-Adb.exe",
]

EMU_PORTS = ("16384", "16416", "16448", "7555", "62001", "21503", "5555")

ADB = ""


# ---------------------------------------------------------------------------
# 输出
# ---------------------------------------------------------------------------
def ok(msg):
    print("   [OK] %s" % msg, flush=True)


def warn(msg):
    print("   [!]  %s" % msg, flush=True)


def bad(msg):
    print("   [X]  %s" % msg, flush=True)


def note(msg):
    print("   ... %s" % msg, flush=True)


def head(msg):
    print("\n== %s ==" % msg, flush=True)


# ---------------------------------------------------------------------------
# 子进程
# ---------------------------------------------------------------------------
def run(cmd, timeout=120):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        return p.returncode, p.stdout or "", p.stderr or ""
    except FileNotFoundError:
        return 127, "", "not found"
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except Exception as exc:
        return 1, "", str(exc)


def sh(*args, timeout=60):
    return run([ADB] + list(args), timeout=timeout)


# ---------------------------------------------------------------------------
# 环境自检
# ---------------------------------------------------------------------------
def check_python():
    head("Python")
    ver = "%d.%d.%d" % sys.version_info[:3]
    if sys.version_info < (3, 9):
        bad("Python %s is too old (3.9+ required): %s" % (ver, sys.executable))
        return False
    ok("Python %s" % ver)
    if "WindowsApps" in sys.executable:
        warn("Using the Windows Store Python stub; install Python directly if Frida fails")
    return True


def frida_version():
    code, out, _ = run([sys.executable, "-c", "import frida;print(frida.__version__)"], timeout=120)
    if code == 0:
        return out.strip()
    return ""


def check_frida(fix):
    head("Frida (host)")
    ver = frida_version()
    if ver:
        ok("frida %s" % ver)
        if not ver.startswith(REQUIRED_FRIDA):
            warn("Recommended: %s; installed: %s. Match the emulator server version" % (REQUIRED_FRIDA, ver))
        return True
    bad("Frida is not installed")
    if not fix:
        note("Run 00_环境自检与修复.bat to install it automatically")
        return False
    note("Installing frida==%s ..." % REQUIRED_FRIDA)
    code, out, err = run([sys.executable, "-m", "pip", "install",
                          "frida==%s" % REQUIRED_FRIDA, "-q"], timeout=900)
    if code == 0 and frida_version():
        ok("Frida installed: %s" % frida_version())
        return True
    bad("Frida installation failed")
    if err:
        note(err.strip().splitlines()[-1] if err.strip() else "")
    note("Install manually: %s -m pip install frida==%s" % (sys.executable, REQUIRED_FRIDA))
    return False


def find_adb():
    global ADB
    head("adb")
    found = ""
    which = shutil.which("adb")
    if which and Path(which).is_file():
        code, _, _ = run([which, "version"], timeout=20)
        if code == 0:
            found = which
    if not found:
        for cand in ADB_CANDIDATES:
            if not cand:
                continue
            p = Path(cand)
            if not p.is_file():
                continue
            code, _, _ = run([str(p), "version"], timeout=20)
            if code == 0:
                found = str(p)
                break
    if not found:
        bad("adb.exe not found")
        note("Extract platform-tools into this folder or install it at one of:")
        note("  %s" % (HERE / "platform-tools" / "adb.exe"))
        note(r"  C:\platform-tools\adb.exe")
        note(r"  %%LOCALAPPDATA%%\Android\Sdk\platform-tools\adb.exe")
        note("Alternatively, launch MuMu / LDPlayer and use its bundled adb")
        return ""
    ADB = found
    ok("adb: %s" % found)
    if "MuMu" in found or "Netease" in found:
        warn("Using emulator-bundled adb; prefer platform-tools if ports conflict")
    run([ADB, "start-server"], timeout=60)
    return found


def list_devices(connect_auto=True):
    if not ADB:
        return []
    if connect_auto:
        for port in EMU_PORTS:
            run([ADB, "connect", "127.0.0.1:%s" % port], timeout=8)
    code, out, _ = run([ADB, "devices"], timeout=20)
    if code != 0:
        return []
    devs = []
    for line in out.splitlines()[1:]:
        line = line.strip()
        if not line or "\t" not in line:
            continue
        serial, state = line.split("\t", 1)
        if state.strip() == "device":
            devs.append(serial.strip())
    return devs


def device_account(serial):
    """读设备上已登录的 Google 账号，拿不到就返回空。"""
    code, out, _ = run([ADB, "-s", serial, "shell",
                        "dumpsys account 2>/dev/null | grep -o 'Account {[^}]*}'"], timeout=25)
    if code == 0 and out.strip():
        m = re.search(r"Account \{name=([^,]+), type=com\.google\}", out)
        if m:
            return m.group(1).strip()
    # 退一步：读 GMS 数据库
    code, out, _ = run([ADB, "-s", serial, "shell",
                        "content query --uri content://com.google.android.gms.accounts/accounts "
                        "2>/dev/null"], timeout=25)
    if code == 0 and out.strip():
        m = re.search(r"name=([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+)", out)
        if m:
            return m.group(1).strip()
    return ""


def check_device():
    head("Emulator devices")
    devs = list_devices()
    if not devs:
        bad("No online devices detected")
        note("Start the emulator and enable ADB debugging / local connection")
        note("Tried ports: %s" % ", ".join(EMU_PORTS))
        return None

    ok("Online devices: %d" % len(devs))
    rows = []
    for d in devs:
        acct = device_account(d)
        code, boot, _ = run([ADB, "-s", d, "shell", "getprop sys.boot_completed"], timeout=15)
        booted = boot.strip() == "1"
        rows.append({"serial": d, "account": acct, "booted": booted})
        print("     %-22s %s  %s" % (d, "booted" if booted else "not booted",
                                     acct or "no Google account"))

    # 直接用第一台「启动完成 + 有账号」的设备。实际使用中只会有台模拟器在跑。
    good = [r for r in rows if r["booted"] and r["account"]]

    if not good:
        bad("No Google account detected on a booted emulator")
        note("Check in order:")
        note("  1) Sign in to a Google account in emulator Settings")
        note("  2) Install and open Google Play services and Play Store")
        note("  3) Check connectivity in the emulator browser")
        note("  4) If just booted, wait 30 seconds and retry")
        return None

    pick = good[0]
    ok("Account: %s" % pick["account"])
    return pick["serial"]


def check_root(serial):
    head("Root access")
    code, out, _ = sh("-s", serial, "shell", "id", timeout=20)
    out = (out or "").strip()
    if "uid=0" in out:
        ok("Root available")
        return True
    note("Trying adb root ...")
    sh("-s", serial, "root", timeout=20)
    code, out, _ = sh("-s", serial, "shell", "id", timeout=20)
    if "uid=0" in (out or ""):
        ok("Root available")
        return True
    bad("Root access is unavailable")
    note("Enable root in emulator settings (MuMu: Settings > Other > Root)")
    return False


def check_packages(serial):
    head("Required apps")
    ok_all = True
    code, out, _ = sh("-s", serial, "shell", "pm list packages", timeout=40)
    pkgs = out or ""
    for label, pkg in (("Play Store", "com.android.vending"),
                       ("Google One", "com.google.android.apps.subscriptions.red"),
                       ("Google Play services", "com.google.android.gms")):
        if pkg in pkgs:
            ok("%s installed" % label)
        else:
            bad("%s missing (%s)" % (label, pkg))
            ok_all = False
    if not ok_all:
        note("Install Play Store and Google One in the emulator, then sign in")
    return ok_all


def check_module():
    head("Billing module")
    if MODULE_APK.is_file():
        ok("module_910.apk found (%.0f KB)" % (MODULE_APK.stat().st_size / 1024))
        return True
    bad("Missing _plan_a_lib\\modules\\module_910.apk")
    note("This Billing 9.1.0 file is required; extract the entire folder")
    return False


def write_env_local():
    head("Environment record")
    p = HERE / "_env.local.bat"
    try:
        p.write_text('@echo off\r\nrem generated by pro_trials.py - do not edit\r\n'
                     'set "ADB_PATH=%s"\r\n' % ADB, encoding="ascii")
        ok("Wrote %s" % p.name)
    except Exception as exc:
        warn("Could not write _env.local.bat: %s" % exc)


def env_check(fix):
    print("=" * 64)
    print("  Pro trial stack · environment check%s" % (" (auto-fix)" if fix else ""))
    print("=" * 64)
    py_ok = check_python()
    fr_ok = check_frida(fix)
    adb_ok = find_adb()
    if not adb_ok:
        print("\n[X] Environment incomplete: resolve the adb issue first\n")
        return None
    serial = check_device()
    if not serial:
        print("\n[X] Environment incomplete: sign in to Google on the emulator\n")
        return None
    root_ok = check_root(serial)
    pkg_ok = check_packages(serial)
    mod_ok = check_module()
    write_env_local()
    global ADB
    if adb_ok:
        pass
    if not (py_ok and fr_ok and root_ok and pkg_ok and mod_ok):
        print("\n[X] Environment check failed; address the messages above and retry\n")
        return None
    print("\n[OK] Environment check passed\n")
    return serial


# ---------------------------------------------------------------------------
# 周期 → 月数
# ---------------------------------------------------------------------------
_PERIOD_RE = re.compile(r"P(?:(\d+)Y)?(?:(\d+)M)?(?:(\d+)W)?(?:(\d+)D)?")


def period_to_months(period):
    if not period:
        return 0.0
    m = _PERIOD_RE.fullmatch(str(period).strip())
    if not m:
        return 0.0
    years = int(m.group(1) or 0)
    months = int(m.group(2) or 0)
    weeks = int(m.group(3) or 0)
    days = int(m.group(4) or 0)
    return years * 12 + months + weeks * 7 / 30.0 + days / 30.0


def months_label(m):
    if m <= 0:
        return "?"
    if abs(m - round(m)) < 0.01:
        n = int(round(m))
        if n % 12 == 0 and n >= 12:
            return "%d months (%d years)" % (n, n // 12)
        return "%d months" % n
    return "%.1f months" % m


# ---------------------------------------------------------------------------
# 加载桥接库
# ---------------------------------------------------------------------------
def load_bridge(serial):
    for p in (str(LIB_DIR), str(HERE)):
        if os.path.isdir(p) and p not in sys.path:
            sys.path.insert(0, p)
    try:
        import multiline_ultra as M
    except Exception as exc:
        bad("Cannot import the Billing bridge: %s" % exc)
        note("Make sure _plan_a_lib is next to this script")
        raise SystemExit(1)
    try:
        import plan_a_device as device
        device.SERIAL = serial
        device.pick_device = lambda: None
        device.ADB = ADB or device.find_adb()
    except Exception as exc:
        bad("Cannot import the device module: %s" % exc)
        raise SystemExit(1)
    return M


# ---------------------------------------------------------------------------
# 扫描
# ---------------------------------------------------------------------------
def scan_trials(bridge, candidates):
    print("[1/3] Querying %d candidate SKUs ..." % len(candidates))
    try:
        offers = bridge.query(candidates)
    except Exception as exc:
        print("      Query failed: %s" % exc)
        print("      Check the network, Play Store, and Frida connection")
        return None
    print("      Returned %d offers" % len(offers))

    trials, skipped = [], []
    seen = set()
    for row in offers:
        prod = row.get("product")
        token = row.get("token")
        if not prod or not token or prod in seen:
            continue
        phases = row.get("phases")
        if not isinstance(phases, list) or not phases:
            continue
        h = phases[0]
        try:
            micros = int(h.get("micros") or -1)
        except (TypeError, ValueError):
            continue
        if micros != 0:
            continue
        months = period_to_months(h.get("period"))
        if months <= 0:
            continue
        seen.add(prod)
        item = {"product": prod, "offerId": row.get("id") or "(base)",
                "token": token, "period": h.get("period"), "months": months}
        if abs(months - EXCLUDED_MONTHS) < 0.01:
            skipped.append(item)
            continue
        trials.append(item)

    trials.sort(key=lambda x: x["months"])
    if skipped:
        print("      Excluded %d 15-month offers (checkout fails with this tier):" % len(skipped))
        for s in skipped:
            print("        - %s" % s["product"])
    return trials


def print_trials(trials):
    if not trials:
        print("      No available free trials")
        return
    print("\n[2/3] Available free trials (shortest first):")
    print("      %-3s %-32s %-16s %s" % ("#", "SKU", "Offer", "Duration"))
    print("      " + "-" * 70)
    for i, t in enumerate(trials, 1):
        print("      %-3d %-32s %-16s %s"
              % (i, t["product"], t["offerId"], months_label(t["months"])))
    print("      " + "-" * 70)
    print("      %d offers; longest %s; shortest %s"
          % (len(trials), months_label(trials[-1]["months"]),
             months_label(trials[0]["months"])))
    print("      Entitlement may last about %s (longest trial; durations do not add up)"
          % months_label(trials[-1]["months"]))


def launch_stack(bridge, trials):
    if not trials:
        print("[X] No trials available to open")
        return False
    items = [{"product": t["product"], "offerToken": t["token"], "keep": False}
             for t in trials]
    print("\n[3/3] Opening checkout with %d trials ..." % len(items))
    try:
        bridge.launch({"action": "launch", "stage": "stack-trials", "oldToken": "",
                       "items": items,
                       "expectedProducts": [t["product"] for t in trials]})
    except Exception as exc:
        print("      Failed to open checkout: %s" % exc)
        print("      Check the network, any pending order, and Play Store")
        return False
    print("      Checkout opened")
    return True


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------
def main():
    global ADB
    ap = argparse.ArgumentParser(description="Pro trial stack checkout")
    ap.add_argument("--serial", default=None)
    ap.add_argument("--scan", action="store_true")
    ap.add_argument("--env", action="store_true", help="environment check only")
    ap.add_argument("--fix", action="store_true", help="install missing dependencies during environment check")
    ap.add_argument("--list-devices", action="store_true")
    ap.add_argument("--skus", default=None)
    args = ap.parse_args()

    if args.list_devices:
        find_adb()
        devs = list_devices()
        if not devs:
            print("No online devices")
            return 1
        for d in devs:
            print("%-22s %s" % (d, device_account(d) or "no Google account"))
        return 0

    # 指定了设备就直接用它，但仍做基础环境检查
    if args.serial:
        if not find_adb():
            return 1
        ADB = ADB or ""
        if args.env:
            return 0 if env_check(args.fix) else 1
        check_python()
        if not frida_version():
            bad("Frida is not installed")
            note("Run 00_环境自检与修复.bat or use --env --fix")
            return 1
        if not check_module():
            return 1
        serial = args.serial
        if serial not in list_devices():
            bad("Device %s is offline" % serial)
            run([ADB, "connect", serial], timeout=10)
            if serial not in list_devices():
                return 1
        acct = device_account(serial)
        if not acct:
            bad("No Google account detected on device %s" % serial)
            note("Sign in on the emulator and check Play Store, Google One, and network access")
            return 1
        ok("Device %s (%s)" % (serial, acct))
    else:
        serial = env_check(args.fix)
        if not serial:
            return 1
        if args.env:
            return 0

    candidates = CANDIDATE_SKUS
    if args.skus:
        candidates = [s.strip() for s in args.skus.split(",") if s.strip()]

    M = load_bridge(serial)
    try:
        with M.FridaBridge() as bridge:
            trials = scan_trials(bridge, candidates)
            if trials is None:
                return 1
            print_trials(trials)
            if args.scan:
                print("\n--scan mode: checkout not opened")
                return 0
            if not trials:
                return 1
            if not launch_stack(bridge, trials):
                return 1
            print("""
---------------------------------------------------------------
Review the checkout in the emulator:

  • Title should show Google AI Pro (5 TB) plus additional items
  • Check today's total and all future renewal dates and prices
  • Additional items may be collapsed in the checkout view

If the terms are correct, the final confirmation is manual in Google Play.
The script does not click Subscribe or verify a completed purchase.

Each item can renew separately. Check the actual subscription terms.
---------------------------------------------------------------""")
            return 0
    except Exception as exc:
        print("\n[X] Error: %s" % exc)
        print("    If the Frida connection failed, restart Google One in the emulator.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
