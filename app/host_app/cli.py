#!/usr/bin/env python
"""CLI for the Basilisk V3 Pro host tool (patched firmware).

Usage examples:
  python cli.py info
  python cli.py selftest
  python cli.py rm set 6 ; python cli.py rm get
  python cli.py dpi set 1600 ; python cli.py dpi get
  python cli.py dpi-stages set 2 400,800,1600,2400,3200
  python cli.py poll set 500
  python cli.py scroll-mode set 0        # 0=tactile 1=free-spin
  python cli.py scroll-accel set 1
  python cli.py smart-reel set 0
  python cli.py brightness set scroll 200 ; python cli.py brightness set logo 200
  python cli.py effect static 255 0 0 ; python cli.py effect wave 1 ; python cli.py effect none
  python cli.py effect custom "#ff0000,#00ff00,..."   (13 colors)
"""
import argparse
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import razer_proto as P          # noqa: E402
from device import Device, RazerError   # noqa: E402

LEDS = {"scroll": P.LED_SCROLL, "logo": P.LED_LOGO}


def parse_bool(s):
    s = str(s).strip().lower()
    if s in ("1", "on", "true", "yes"):
        return 1
    if s in ("0", "off", "false", "no"):
        return 0
    raise argparse.ArgumentTypeError("expected 0/1")


def parse_hex_color(s):
    s = s.strip().lstrip("#")
    if len(s) != 6:
        raise ValueError("color must be RRGGBB")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def print_state(d):
    info = d.info()
    print("firmware      :", info["fw"])
    print("serial        :", info["serial"])
    print("device mode   :", info["device_mode"])
    print("RM            :", info["rm"])
    try:
        x, y = d.dpi_get()
        print("DPI           : x=%d y=%d" % (x, y))
    except RazerError as e:
        print("DPI           : ERROR", e)
    try:
        active, stages = d.dpi_stages_get()
        print("DPI stages    : active=%d  %s" % (active, ", ".join("%dx%d" % (sx, sy) for sx, sy in stages)))
    except RazerError as e:
        print("DPI stages    : ERROR", e)
    try:
        print("poll rate     : %s Hz" % d.poll_rate_get())
    except RazerError as e:
        print("poll rate     : ERROR", e)
    try:
        m = d.scroll_mode_get()
        print("scroll mode   : %d (%s)" % (m, P.SCROLL_NAMES.get(m, "?")))
        print("scroll accel  :", d.scroll_accel_get())
        print("smart reel    :", d.smart_reel_get())
    except RazerError as e:
        print("scroll        : ERROR", e)
    try:
        print("brightness    : scroll=%d logo=%d" % (d.brightness_get(P.LED_SCROLL),
                                                     d.brightness_get(P.LED_LOGO)))
    except RazerError as e:
        print("brightness    : ERROR", e)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Basilisk V3 Pro patched-firmware host CLI")
    sub = ap.add_subparsers(dest="cmd")

    sub.add_parser("info")
    sub.add_parser("selftest")

    p = sub.add_parser("rm"); p.add_argument("op", choices=["get", "set"]); p.add_argument("value", nargs="?", type=int)

    p = sub.add_parser("dpi"); p.add_argument("op", choices=["get", "set"])
    p.add_argument("x", nargs="?", type=int); p.add_argument("y", nargs="?", type=int)

    p = sub.add_parser("dpi-stages"); p.add_argument("op", choices=["get", "set"])
    p.add_argument("active", nargs="?", type=int)
    p.add_argument("stages", nargs="?", help="comma list of DPI values, e.g. 400,800,1600,2400,3200")

    p = sub.add_parser("poll"); p.add_argument("op", choices=["get", "set"]); p.add_argument("hz", nargs="?", type=int)

    p = sub.add_parser("scroll-mode"); p.add_argument("op", choices=["get", "set"]); p.add_argument("mode", nargs="?", type=int)
    p = sub.add_parser("scroll-accel"); p.add_argument("op", choices=["get", "set"]); p.add_argument("v", nargs="?", type=parse_bool)
    p = sub.add_parser("smart-reel"); p.add_argument("op", choices=["get", "set"]); p.add_argument("v", nargs="?", type=parse_bool)

    p = sub.add_parser("brightness"); p.add_argument("op", choices=["get", "set"])
    p.add_argument("led", nargs="?", choices=list(LEDS))
    p.add_argument("value", nargs="?", type=int)

    p = sub.add_parser("effect")
    p.add_argument("kind", choices=["none", "static", "spectrum", "wave", "reactive", "breath", "breath-random", "custom"])
    p.add_argument("args", nargs="*")

    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help()
        return 1

    try:
        d = Device.open_first()
    except RazerError as e:
        print("ERROR:", e)
        return 2
    try:
        if a.cmd == "info":
            print_state(d)

        elif a.cmd == "selftest":
            print_state(d)
            print("selftest: read-only queries completed")

        elif a.cmd == "rm":
            if a.op == "set":
                if a.value is None:
                    ap.error("rm set needs a value 1..12")
                print("RM ->", d.rm_set(a.value))
            else:
                print("RM =", d.rm_get())

        elif a.cmd == "dpi":
            if a.op == "set":
                if a.x is None:
                    ap.error("dpi set needs X [Y]")
                x, y = d.dpi_set(a.x, a.y if a.y is not None else a.x)
                print("DPI -> x=%d y=%d" % (x, y))
            else:
                x, y = d.dpi_get()
                print("DPI x=%d y=%d" % (x, y))

        elif a.cmd == "dpi-stages":
            if a.op == "set":
                if a.active is None or not a.stages:
                    ap.error('dpi-stages set ACTIVE "d1,d2,..."')
                vals = [int(v) for v in a.stages.split(",") if v.strip()]
                st = [(v, v) for v in vals]
                act, got = d.dpi_stages_set(a.active, st)
                print("DPI stages -> active=%d %s" % (act, ", ".join("%dx%d" % s for s in got)))
            else:
                act, got = d.dpi_stages_get()
                print("active=%d" % act)
                for i, (x, y) in enumerate(got, 1):
                    print("  stage %d: %dx%d" % (i, x, y))

        elif a.cmd == "poll":
            if a.op == "set":
                if a.hz is None:
                    ap.error("poll set needs 125|500|1000")
                print("poll rate -> %s Hz" % d.poll_rate_set(a.hz))
            else:
                print("poll rate = %s Hz" % d.poll_rate_get())

        elif a.cmd == "scroll-mode":
            if a.op == "set":
                if a.mode is None:
                    ap.error("scroll-mode set 0|1")
                print("scroll mode -> %d (%s)" % (d.scroll_mode_set(a.mode), P.SCROLL_NAMES.get(a.mode, "?")))
            else:
                m = d.scroll_mode_get()
                print("scroll mode = %d (%s)" % (m, P.SCROLL_NAMES.get(m, "?")))

        elif a.cmd == "scroll-accel":
            if a.op == "set":
                if a.v is None:
                    ap.error("scroll-accel set 0|1")
                print("scroll accel ->", d.scroll_accel_set(a.v))
            else:
                print("scroll accel =", d.scroll_accel_get())

        elif a.cmd == "smart-reel":
            if a.op == "set":
                if a.v is None:
                    ap.error("smart-reel set 0|1")
                print("smart reel ->", d.smart_reel_set(a.v))
            else:
                print("smart reel =", d.smart_reel_get())

        elif a.cmd == "brightness":
            if a.op == "set":
                if a.led is None or a.value is None:
                    ap.error("brightness set scroll|logo VALUE")
                print("brightness -> %d" % d.brightness_set(LEDS[a.led], a.value))
            else:
                for name, led in LEDS.items():
                    print("brightness %s = %d" % (name, d.brightness_get(led)))

        elif a.cmd == "effect":
            k = a.kind
            v = a.args
            if k == "none":
                d.apply_effect(lambda led: P.effect_none(led))
                print("effect applied")
            elif k == "spectrum":
                d.apply_effect(lambda led: P.effect_spectrum(led))
                print("effect applied")
            elif k == "static":
                rgb = parse_hex_color(v[0]) if (v and len(v[0]) in (6, 7) and not v[0].isdigit()) else tuple(int(x) for x in v[:3])
                d.apply_effect(lambda led: P.effect_static(rgb, led))
                print("effect applied")
            elif k == "wave":
                direction = int(v[0]) if v else 1
                d.apply_effect(lambda led: P.effect_wave(direction, led))
                print("effect applied")
            elif k == "reactive":
                speed = int(v[0]); rgb = tuple(int(x) for x in v[1:4])
                d.apply_effect(lambda led: P.effect_reactive(speed, rgb, led))
                print("effect applied")
            elif k == "breath":
                rgb = tuple(int(x) for x in v[:3])
                d.apply_effect(lambda led: P.effect_breath_single(rgb, led))
                print("effect applied")
            elif k == "breath-random":
                d.apply_effect(lambda led: P.effect_breath_random(led))
                print("effect applied")
            elif k == "custom":
                cols = [parse_hex_color(c) for c in v[0].split(",")]
                d.set_custom_frame(cols)
                print("custom effect applied")
    except (RazerError, ValueError) as e:
        print("ERROR:", e)
        return 1
    finally:
        d.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
