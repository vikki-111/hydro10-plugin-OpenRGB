#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.hydra10_frame import (  # noqa: E402
    build_direct_frame,
    build_info_query,
    load_led_indices,
    row_pattern,
    solid_colors,
)

VID = 0x258A
PID = 0x010C
INTERFACE = 1


def require_hid():
    try:
        import hid  # type: ignore
    except ImportError:
        sys.exit(
            "Python hidapi is missing. Run: "
            "uv run --with hidapi python tools/probe_hydra10.py --info"
        )
    return hid


def matches_hydra10_device(device: dict) -> bool:
    if device.get("interface_number") != INTERFACE:
        return False

    product = device.get("product_string") or ""
    if product and "hydra 10" not in product.lower():
        return False

    usage_page = device.get("usage_page") or 0
    usage = device.get("usage") or 0
    if usage_page not in (0, 0xFF00):
        return False
    if usage_page == 0xFF00 and usage != 0x0001:
        return False
    return True


def find_device(hid) -> dict | None:
    for device in hid.enumerate(VID, PID):
        if matches_hydra10_device(device):
            return device
    return None


def print_device(device: dict) -> None:
    print(f"path:        {device.get('path')}")
    print(f"product:     {device.get('product_string')}")
    print(f"manufacturer:{device.get('manufacturer_string')}")
    print(f"interface:   {device.get('interface_number')}")
    print(f"usage_page:  {device.get('usage_page')}")
    print(f"usage:       {device.get('usage')}")


def open_device(hid, device: dict):
    handle = hid.device()
    try:
        handle.open_path(device["path"])
    except Exception as error:  # noqa: BLE001 - hidapi raises different types
        sys.exit(
            f"Could not open {device['path']}: {error}\n"
            "Install the udev rule: sudo scripts/install_udev.sh"
        )
    return handle


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Wired Hydra 10 bring-up probe (read-only info + optional direct-LED test)"
    )
    parser.add_argument("--list", action="store_true", help="list matching HID devices")
    parser.add_argument("--info", action="store_true", help="send the read-only 0x82 info query")
    parser.add_argument(
        "--test",
        choices=("solid", "row"),
        help="write a volatile direct-LED test frame (not read-only)",
    )
    parser.add_argument("--color", default="ff0000", help="solid color as RRGGBB")
    parser.add_argument("--dry-run", action="store_true", help="print the frame instead of sending")
    args = parser.parse_args()

    led_indices = load_led_indices()

    if args.dry_run:
        if not args.test:
            parser.error("--dry-run requires --test")
        colors = (
            solid_colors(len(led_indices), tuple(bytes.fromhex(args.color)))
            if args.test == "solid"
            else row_pattern(len(led_indices))
        )
        frame = build_direct_frame(colors, led_indices)
        print(f"frame: {frame[:8].hex(' ')} ... {len(frame)} bytes")
        return

    hid = require_hid()

    if args.list:
        devices = list(hid.enumerate(VID, PID))
        if not devices:
            print("No 258a:010c device found. Switch to Wired mode and connect USB-C.")
            return
        for device in devices:
            print_device(device)
            print()
        return

    device = find_device(hid)
    if device is None:
        sys.exit("Hydra 10 vendor interface not found. Use Wired mode and USB-C.")

    print_device(device)
    handle = open_device(hid, device)
    try:
        if args.info:
            handle.send_feature_report(build_info_query())
            response = bytes(handle.get_feature_report(0x06, 520))
            print(f"info: {response.hex(' ')}")
            if len(response) > 13:
                print(f"model_id_byte13: 0x{response[13]:02x}")
        if args.test:
            colors = (
                solid_colors(len(led_indices), tuple(bytes.fromhex(args.color)))
                if args.test == "solid"
                else row_pattern(len(led_indices))
            )
            frame = build_direct_frame(colors, led_indices)
            handle.send_feature_report(frame)
            print(f"sent {args.test} frame ({len(frame)} bytes)")
    finally:
        handle.close()


if __name__ == "__main__":
    main()
