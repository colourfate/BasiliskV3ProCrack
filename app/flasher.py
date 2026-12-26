#!/usr/bin/env python
"""Basilisk V3 Pro (wired) HID firmware flasher.

Usage:
  python flasher.py info
  python flasher.py flash <image.bin> [--verify]
        # normal use: app device -> bootloader -> flash
  python flasher.py flash-bl <image.bin> [--verify]
        # device already in bootloader / user will put it there now (waits up to 60s)
  python flasher.py restore            # flash the original factory image
"""
import argparse, os, struct, sys, time

try:
    import hid
except Exception as e:  # pragma: no cover
    print("ERROR: python package 'hidapi' is required (pip install hidapi):", e)
    sys.exit(2)

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
ORIG_IMG = os.path.join(ROOT, "firmware", "fw_original_v3.00.01.bin")
VID = 0x1532
PID_APP = 0x00AA
PID_BL = 0x110E
DEFAULT_START = 0x27000
CHUNK = 64
MAX_RETRY = 10

# ---------------- Razer report helpers ----------------

def make_buf(report_id, cls, cmd_id, args=b"", data_size=None, txn=0):
    rep = bytearray(90)
    rep[0] = 0              # status
    rep[1] = txn & 0xff     # transaction id
    rep[2] = 0; rep[3] = 0  # remaining packets
    rep[4] = 0              # protocol type
    rep[5] = (len(args) if data_size is None else data_size) & 0xff
    rep[6] = cls & 0xff
    rep[7] = cmd_id & 0xff
    rep[8:8 + len(args)] = args[:80]
    crc = 0
    for b in rep[2:88]:
        crc ^= b
    rep[88] = crc
    rep[89] = 0
    return bytes([report_id & 0xff]) + bytes(rep)   # 91 bytes


def be32(v):
    return struct.pack(">I", v & 0xffffffff)


def dev_send_feature(dev, buf91):
    return dev.send_feature_report(list(buf91))


def dev_get_feature(dev, report_id, length=91):
    try:
        r = dev.get_feature_report(report_id, length)
        return bytes(r) if r else b""
    except Exception:
        return b""


def transact(dev, report_id, cls, cmd_id, args=b"", data_size=None, getretry=5, delay_ms=10):
    """send feature report + read response. Returns (ok, resp91_or_None)."""
    req = make_buf(report_id, cls, cmd_id, args, data_size)
    for attempt in range(3):
        try:
            dev_send_feature(dev, req)
        except Exception as e:
            if attempt == 2:
                return False, None
            time.sleep(0.05)
            continue
        for _ in range(getretry):
            time.sleep(delay_ms / 1000.0)
            r = dev_get_feature(dev, report_id, 91)
            if len(r) >= 91 and r[1] in (0, 1, 2) and r[7] == (cls & 0xff) and r[8] == (cmd_id & 0xff):
                return True, r
    return False, None


# ---------------- device discovery ----------------

def _paths(vid, pid):
    try:
        return hid.enumerate(vid, pid)
    except Exception:
        return []


def open_path(path):
    dev = hid.device()
    dev.open_path(path)
    return dev


def probe_app():
    """Find the application HID interface & identify firmware flavour.
    Returns dict: path, dev, state ('old'|'new'), report_id ('0'|2), info."""
    cands = []
    for d in _paths(VID, PID_APP):
        p = d.get("path")
        try:
            dev = open_path(p)
        except Exception:
            continue
        state = None
        # patched firmware: RM feature query (2-byte feature report)
        try:
            r = bytes(dev.get_feature_report(3, 2))
            if len(r) >= 2 and r[0] == 3 and r[1] <= 12:
                state = "new"
        except Exception:
            pass
        if state is None:
            # patched firmware variant: control channel (91 bytes) responds, RM query does not
            try:
                r = dev_get_feature(dev, 2, 91)
                if len(r) == 91 and r[0] == 2:
                    state = "new"
            except Exception:
                pass
        if state is None:
            # stock firmware: original 91-byte control channel
            try:
                r = dev_get_feature(dev, 0, 91)
                if len(r) == 91 and r[0] == 0:
                    state = "old"
            except Exception:
                pass
        if state is None:
            try: dev.close()
            except Exception: pass
            continue
        cands.append({"path": p, "dev": dev, "state": state, "enum": d})
    if not cands:
        return None
    # prefer the interface that answers the Razer channel
    for c in cands:
        rid = 0 if c["state"] == "old" else 2
        ok, resp = transact(c["dev"], rid, 0x00, 0x87, b"\x00" * 8, data_size=8, getretry=3, delay_ms=20)
        if ok:
            c["razer_report_id"] = rid
            c["fwver_resp"] = resp
            for o in cands:
                if o is not c:
                    try: o["dev"].close()
                    except Exception: pass
            return c
    # no razer answer (e.g. already partially broken firmware) - return first
    c = cands[0]
    c["razer_report_id"] = 0 if c["state"] == "old" else 2
    c["fwver_resp"] = None
    return c


def probe_bootloader():
    for d in _paths(VID, PID_BL):
        try:
            dev = open_path(d["path"])
        except Exception:
            continue
        r = dev_get_feature(dev, 0, 91)
        if len(r) == 91:
            return {"path": d["path"], "dev": dev, "enum": d}
        dev.close()
    return None


def fwver_from_resp(resp):
    if not resp:
        return None
    args = resp[9:9 + 80]
    # firmware version bytes: "{major}.{minor:02d}.{patch:02d}" (fallback: args[4..6])
    try:
        if 1 <= args[0] <= 99:
            return f"{args[0]}.{args[1]:02d}.{args[2]:02d}"
        return f"{args[4]}.{args[5]:02d}.{args[6]:02d}"
    except Exception:
        return args[:12].hex()


# ---------------- operations ----------------

def do_info():
    print("== enumerate %04x:%04x ==" % (VID, PID_APP))
    for d in _paths(VID, PID_APP):
        print("  path=%r iface=%s usage_page=%s usage=%s product=%r" % (
            d.get("path"), d.get("interface_number"), d.get("usage_page"), d.get("usage"),
            d.get("product_string")))
    a = probe_app()
    if not a:
        print("no application device usable via hidapi (unplugged?)")
    else:
        print("APP device: state=%s razer_report_id=%s fwver=%s (raw=%s)" % (
            a["state"], a["razer_report_id"], fwver_from_resp(a.get("fwver_resp")),
            (a.get("fwver_resp") or b"")[9:17].hex()))
        if a["state"] == "new":
            r3 = dev_get_feature(a["dev"], 3, 2)
            print("  RM feature =", list(r3))
        try: a["dev"].close()
        except Exception: pass
    bl = probe_bootloader()
    print("BOOTLOADER (%04x:%04x): %s" % (VID, PID_BL, "present" if bl else "absent"))
    if bl:
        try: bl["dev"].close()
        except Exception: pass


def enter_bootloader(app):
    rid = app["razer_report_id"]
    buf = make_buf(rid, 0x00, 0x04, bytes([1, 0]), data_size=2)   # enter bootloader
    print("  -> entering bootloader ...")
    try:
        dev_send_feature(app["dev"], buf)
    except Exception as e:
        print("  (send returned exception, device may already be rebooting):", e)
    try: app["dev"].close()
    except Exception: pass


def wait_bootloader(timeout=40):
    t0 = time.time()
    while time.time() - t0 < timeout:
        bl = probe_bootloader()
        if bl:
            return bl
        time.sleep(0.25)
    return None


def wait_app(timeout=40):
    t0 = time.time()
    while time.time() - t0 < timeout:
        a = probe_app()
        if a:
            return a
        time.sleep(0.25)
    return None


def dfu_erase(dev, start, end):
    ok, resp = transact(dev, 0, 0x10, 0x01, be32(start) + be32(end), data_size=8, getretry=10, delay_ms=20)
    print("  Erase: %s" % ("OK" if ok else "FAILED"))
    return ok


def dfu_program(dev, start, image, verbose=True):
    total = len(image)
    n = (total + CHUNK - 1) // CHUNK
    t0 = time.time()
    for i in range(n):
        off = i * CHUNK
        chunk = image[off:off + CHUNK]
        addr = start + off
        args = bytes([len(chunk)]) + be32(addr) + bytes(chunk)
        ok = False
        for r in range(MAX_RETRY):
            ok, resp = transact(dev, 0, 0x10, 0x02, args, data_size=8, getretry=5, delay_ms=2)
            if ok:
                break
            time.sleep(0.002)
        if not ok:
            print("  Program FAILED after %d retries" % MAX_RETRY)
            return False
        if verbose and (i % 256 == 0 or i == n - 1):
            print("  Program %d/%d (%5.1f%%)" % (i + 1, n, 100.0 * (i + 1) / n))
    print("  Program done: %d bytes in %.1fs" % (total, time.time() - t0))
    return True


def dfu_verify_cmd(dev, start, length):
    """Send verify command; actual readback parsing is left to the caller (not required for flashing)."""
    ok, resp = transact(dev, 0, 0x10, 0x83, bytes([length]) + be32(start), data_size=5, getretry=10, delay_ms=5)
    return ok, resp


def dfu_exit(dev):
    try:
        buf = make_buf(0, 0x10, 0x05, b"", data_size=0)
        dev_send_feature(dev, buf)
    except Exception as e:
        print("  Exit send exception (device may reboot):", e)
    try: dev.close()
    except Exception: pass


def _dfu_flash(dev, image, start=DEFAULT_START, do_verify=False):
    if not dfu_erase(dev, start, start + len(image)):
        dfu_exit(dev); return False
    if not dfu_program(dev, start, image):
        dfu_exit(dev); return False
    if do_verify:
        ok, resp = dfu_verify_cmd(dev, start, 0)
        print("  Verify:", "OK" if ok else "FAILED")
    dfu_exit(dev)
    return True


def _after_flash():
    print("waiting for the device to come back ...")
    app2 = wait_app(40)
    if not app2:
        print("WARNING: device did not come back within 40s")
        return 2
    print("device back: fwver=%s" % fwver_from_resp(app2.get("fwver_resp")))
    if app2["state"] == "new":
        r3 = list(dev_get_feature(app2["dev"], 3, 2))
        print("  RM = %s" % (r3[1] if len(r3) >= 2 else "?"))
    try: app2["dev"].close()
    except Exception: pass
    print("FLASH OK")
    return 0


def flash_from_bootloader(path, start=DEFAULT_START, do_verify=False, wait_s=60):
    """Device is already in bootloader - or user will put it there now."""
    image = open(path, "rb").read()
    print("image: %s  (%d bytes)" % (path, len(image)))
    bl = probe_bootloader()
    if not bl:
        print("waiting up to %ds for the mouse in bootloader mode - put the mouse in bootloader now ..." % wait_s, flush=True)
        bl = wait_bootloader(wait_s)
    if not bl:
        print("ERROR: bootloader device not found"); return 1
    print("bootloader connected.")
    dev = bl["dev"]
    time.sleep(0.3)
    if not _dfu_flash(dev, image, start, do_verify):
        print("ERROR: flashing failed"); return 1
    return _after_flash()


def flash_file(path, start=DEFAULT_START, do_verify=False):
    image = open(path, "rb").read()
    print("image: %s  (%d bytes)" % (path, len(image)))
    app = None
    for _ in range(20):            # device may be cycling: retry a few seconds
        app = probe_app()
        if app: break
        time.sleep(0.3)
    if not app:
        bl0 = probe_bootloader()
        if bl0:
            try: bl0["dev"].close()
            except Exception: pass
            print("device not found in normal mode but bootloader present -> flashing directly")
            return flash_from_bootloader(path, start, do_verify, wait_s=5)
        print("ERROR: device not found (check that the mouse is connected)"); return 1
    print("found device: fwver=%s" % fwver_from_resp(app.get("fwver_resp")))
    enter_bootloader(app)
    bl = wait_bootloader(40)
    if not bl:
        print("ERROR: bootloader device did not appear"); return 1
    print("bootloader connected.")
    dev = bl["dev"]
    time.sleep(0.3)
    if not _dfu_flash(dev, image, start, do_verify):
        print("ERROR: flashing failed"); return 1
    return _after_flash()


def main():
    ap = argparse.ArgumentParser(description="Basilisk V3 Pro wired HID flasher")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("info")
    f = sub.add_parser("flash"); f.add_argument("image"); f.add_argument("--start", default="0x27000"); f.add_argument("--verify", action="store_true")
    g = sub.add_parser("flash-bl"); g.add_argument("image"); g.add_argument("--start", default="0x27000"); g.add_argument("--verify", action="store_true")
    sub.add_parser("restore")
    args = ap.parse_args()
    if args.cmd == "info" or args.cmd is None:
        do_info()
        return 0
    if args.cmd == "flash":
        return flash_file(args.image, int(args.start, 0), args.verify)
    if args.cmd == "flash-bl":
        return flash_from_bootloader(args.image, int(args.start, 0), args.verify)
    if args.cmd == "restore":
        if not os.path.exists(ORIG_IMG):
            print("original image missing:", ORIG_IMG); return 1
        return flash_file(ORIG_IMG, DEFAULT_START, False)
    ap.print_help(); return 1


if __name__ == "__main__":
    sys.exit(main())
