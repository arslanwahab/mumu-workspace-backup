"""Inspect a combined Pro-trial + paid Ultra checkout using the existing bridge.

Default mode only lists offers. --checkout explicitly requests a Google Play
checkout; the final purchase is always a manual action inside the emulator.
"""

import argparse
import sys

import pro_trials as pro


ULTRA_SKU = "g1.ai.pro"
EXCLUDED_MONTHS = (15.0, 18.0)


def find_device(serial):
    if not pro.find_adb():
        return None
    devices = pro.list_devices()
    if serial:
        if serial not in devices:
            print("Device %s is not connected. Available: %s" % (serial, ", ".join(devices)))
            return None
    elif len(devices) != 1:
        print("Select one device with --serial. Connected devices: %s" %
              (", ".join(devices) if devices else "none"))
        return None
    else:
        serial = devices[0]
    if not pro.check_python() or not pro.frida_version():
        print("Python 3.9+ and Frida are required")
        return None
    if not pro.check_root(serial) or not pro.check_packages(serial) or not pro.check_module():
        return None
    account = pro.device_account(serial)
    if not account:
        print("No signed-in Google account detected on %s" % serial)
        return None
    print("Device: %s | Account: %s" % (serial, account))
    return serial


def choose_offers(rows):
    trials = {}
    paid_ultra = []
    for row in rows:
        product = row.get("product")
        phases = row.get("phases")
        if not row.get("token") or not isinstance(phases, list) or not phases:
            continue
        first = phases[0]
        try:
            micros = int(first.get("micros"))
        except (ValueError, TypeError):
            continue
        if product == ULTRA_SKU:
            if micros > 0 and first.get("period") == "P1M":
                paid_ultra.append(row)
        elif product in pro.CANDIDATE_SKUS and micros == 0:
            months = pro.period_to_months(first.get("period"))
            if months > 0 and not any(abs(months - x) < 0.01 for x in EXCLUDED_MONTHS):
                trials.setdefault(product, (months, row))
    ordered = [row for months, row in sorted(trials.values(), key=lambda entry: entry[0])]
    return ordered, paid_ultra


def show_offers(trials, ultra):
    print("\nEligible Pro trials (15- and 18-month tiers excluded):")
    for row in trials:
        first = row["phases"][0]
        print("  %s | %s | %s" % (row["product"],
              pro.months_label(pro.period_to_months(first.get("period"))),
              first.get("formatted", "")))
    if not trials:
        print("  None returned")
    print("\nPaid Ultra monthly offers:")
    for row in ultra:
        first = row["phases"][0]
        print("  %s | %s | %s | %s" % (row["product"], row.get("id"),
              first.get("formatted", "price unavailable"), row.get("title", "")))
    if not ultra:
        print("  None returned")


def main():
    parser = argparse.ArgumentParser(description="Inspect paid Ultra + Pro trial offers")
    parser.add_argument("--serial", help="ADB device serial (required if more than one device)")
    parser.add_argument("--checkout", action="store_true", help="request checkout after reviewing prices")
    args = parser.parse_args()

    serial = find_device(args.serial)
    if not serial:
        return 1
    bridge_module = pro.load_bridge(serial)
    try:
        with bridge_module.FridaBridge() as bridge:
            rows = bridge.query([*pro.CANDIDATE_SKUS, ULTRA_SKU])
            trials, ultra = choose_offers(rows)
            show_offers(trials, ultra)
            if not args.checkout:
                print("\nScan complete. No checkout requested.")
                return 0
            if not trials or len(ultra) != 1:
                print("\nCheckout not requested: need Pro trials and exactly one paid Ultra monthly offer.")
                return 1
            price = ultra[0]["phases"][0].get("formatted") or "unknown price"
            print("\nUltra is PAID today (%s), even if Pro trials are free." % price)
            if input("Type OPEN to request checkout (not a purchase): ").strip() != "OPEN":
                print("Canceled; no checkout requested.")
                return 0
            selected = [*trials, ultra[0]]
            items = [{"product": row["product"], "offerToken": row["token"], "keep": False}
                     for row in selected]
            result = bridge.launch({"action": "launch", "stage": "ultra-stack",
                                    "oldToken": "", "items": items,
                                    "expectedProducts": [row["product"] for row in selected]})
            if result.get("code") != 0:
                print("Play did not accept the checkout request: %s" % result)
                return 1
            print("Play accepted the checkout request. Check the emulator screen and the actual amount due.")
            print("No subscription was confirmed by this script.")
            return 0
    except (Exception, KeyboardInterrupt) as exc:
        print("Stopped: %s" % exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
