"""Device access for the Basilisk V3 Pro running the patched firmware.

Wraps hidapi (via flasher.py helpers) and exposes the supported features:
  info, RM feature, DPI + DPI stages, polling rate, scroll mode / acceleration / smart reel,
  LED brightness (scroll wheel / logo), lighting effects + custom 1x13 frame.

All transactions are serialized with a lock. Every write is followed by a read-back by callers.
"""
import os
import sys
import threading
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_TOOLS = os.path.dirname(_HERE)
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import flasher as F           # noqa: E402  (hidapi enumeration + helpers)
import razer_proto as P       # noqa: E402
import hid                    # noqa: E402


class RazerError(Exception):
    def __init__(self, status, msg=""):
        self.status = status
        super().__init__(msg or ("status=0x%02x (%s)" % (status, P.STATUS_NAMES.get(status, "?"))))


class Device:
    def __init__(self, dev, path, enum):
        self._dev = dev
        self.path = path
        self.enum = enum
        self._lock = threading.RLock()
        self._txn = 0x1E

    # ---- discovery -------------------------------------------------------------------------
    @classmethod
    def open_first(cls):
        """Find the patched mouse interface (the interface that answers the RM feature query)."""
        for d in F._paths(F.VID, F.PID_APP):
            dev = None
            try:
                dev = hid.device()
                dev.open_path(d.get("path"))
                r = bytes(dev.get_feature_report(P.REPORT_ID_RM, 2))
                if len(r) >= 2 and r[0] == P.REPORT_ID_RM:
                    return cls(dev, d.get("path"), d)
            except Exception:
                pass
            try:
                if dev is not None:
                    dev.close()
            except Exception:
                pass
        raise RazerError(-1, "patched Basilisk V3 Pro firmware not found (device not connected or stock firmware is running)")

    def close(self):
        with self._lock:
            try:
                self._dev.close()
            except Exception:
                pass

    # ---- low level transaction ----------------------------------------------------------------
    def _next_txn(self):
        self._txn += 1
        if self._txn > 0x1F:
            self._txn = 0x01
        return self._txn

    def xact(self, cmd, tries=8, delay=0.010):
        """Send a Razer control command and wait for its response. Returns Resp."""
        cls, cid, _args, _ds = cmd
        with self._lock:
            txn = self._next_txn()
            req = P.make_request(cmd, txn)
            self._dev.send_feature_report(list(req))
            for _ in range(tries):
                time.sleep(delay)
                r = F.dev_get_feature(self._dev, P.REPORT_ID_RAZER, 91)
                if len(r) >= 91 and r[0] == P.REPORT_ID_RAZER and r[1] in (
                        P.STATUS_NEW, P.STATUS_BUSY, P.STATUS_OK, P.STATUS_FAIL, P.STATUS_UNSUPPORTED):
                    resp = P.parse_response(r)
                    if resp.cls == cls and resp.cmd == cid and resp.txn == txn:
                        if resp.status in (P.STATUS_NEW, P.STATUS_BUSY):
                            continue
                        if not resp.crc_ok:
                            raise RazerError(P.STATUS_FAIL, "bad response CRC")
                        return resp
            raise RazerError(P.STATUS_TIMEOUT, "no response to (class=0x%02x, cmd=0x%02x)" % (cls, cid))

    def call(self, cmd):
        resp = self.xact(cmd)
        if resp.status != P.STATUS_OK:
            raise RazerError(resp.status, "command (0x%02x,0x%02x) failed: %s" % (
                cmd.cls, cmd.id, P.STATUS_NAMES.get(resp.status, hex(resp.status))))
        return resp

    # ---- RM feature -----------------------------------------------------------------------------
    def rm_get(self):
        with self._lock:
            r = F.dev_get_feature(self._dev, P.REPORT_ID_RM, 2)
            if len(r) < 2 or r[0] != P.REPORT_ID_RM:
                raise RazerError(-1, "RM feature read failed")
            return r[1]

    def rm_set(self, value):
        v = int(value) & 0xFF
        with self._lock:
            self._dev.send_feature_report([P.REPORT_ID_RM, v])
            time.sleep(0.02)
        return self.rm_get()

    # ---- info -----------------------------------------------------------------------------------
    def info(self):
        out = {}
        try:
            r = self.call(P.fw_version_updater())
            out["fw"] = P.dec_fw_updater(r.args)
        except RazerError:
            r = self.call(P.fw_version())
            out["fw"] = "%d.%02d" % (r.args[0], r.args[1])
        try:
            out["serial"] = P.dec_serial(self.call(P.serial()).args)
        except RazerError:
            out["serial"] = "?"
        try:
            out["device_mode"] = self.call(P.device_mode_get()).args[0]
        except RazerError:
            out["device_mode"] = None
        out["rm"] = self.rm_get()
        return out

    # ---- DPI ------------------------------------------------------------------------------------
    def dpi_get(self):
        a = self.call(P.dpi_get()).args
        return (a[1] << 8) | a[2], (a[3] << 8) | a[4]

    def dpi_set(self, x, y=None):
        if y is None:
            y = x
        self.call(P.dpi_set(x, y))
        return self.dpi_get()

    def dpi_stages_get(self):
        """Returns (active_stage (1-based), [(x, y), ...])."""
        a = self.call(P.dpi_stages_get()).args
        active = a[1]
        count = a[2]
        stages = []
        off = 3
        for _ in range(min(count, P.DPI_STAGES_MAX)):
            x = (a[off + 1] << 8) | a[off + 2]
            y = (a[off + 3] << 8) | a[off + 4]
            stages.append((x, y))
            off += 7
        return active, stages

    def dpi_stages_set(self, active, stages):
        self.call(P.dpi_stages_set(active, stages))
        return self.dpi_stages_get()

    # ---- polling rate ---------------------------------------------------------------------------
    def poll_rate_get(self):
        a = self.call(P.poll_rate_get()).args
        return P.POLL_CODE_TO_HZ.get(a[0], a[0])

    def poll_rate_set(self, hz):
        self.call(P.poll_rate_set(hz))
        return self.poll_rate_get()

    # ---- scroll wheel ---------------------------------------------------------------------------
    def scroll_mode_get(self):
        return self.call(P.scroll_mode_get()).args[1]

    def scroll_mode_set(self, mode):
        self.call(P.scroll_mode_set(mode))
        return self.scroll_mode_get()

    def scroll_accel_get(self):
        return self.call(P.scroll_accel_get()).args[1]

    def scroll_accel_set(self, on):
        self.call(P.scroll_accel_set(on))
        return self.scroll_accel_get()

    def smart_reel_get(self):
        return self.call(P.smart_reel_get()).args[1]

    def smart_reel_set(self, on):
        self.call(P.smart_reel_set(on))
        return self.smart_reel_get()

    # ---- lighting -------------------------------------------------------------------------------
    def brightness_get(self, led):
        return self.call(P.brightness_get(led)).args[2]

    def brightness_set(self, led, value):
        self.call(P.brightness_set(led, value))
        return self.brightness_get(led)

    def effect(self, cmd):
        """Send an effect command built for a specific LED id (no fallback)."""
        return self.xact(cmd)

    def apply_effect(self, builder):
        """builder(led) -> Cmd. Tries LED_ZERO (all); on failure applies to LED_SCROLL and LED_LOGO.
        Returns the led ids that were applied to."""
        resp = self.xact(builder(P.LED_ZERO))
        if resp.status == P.STATUS_OK:
            return [P.LED_ZERO]
        if resp.status in (P.STATUS_FAIL,):
            done = []
            for led in (P.LED_SCROLL, P.LED_LOGO):
                r = self.xact(builder(led))
                if r.status != P.STATUS_OK:
                    raise RazerError(r.status, "effect failed for led 0x%02x" % led)
                done.append(led)
            return done
        raise RazerError(resp.status, "effect failed: %s" % P.STATUS_NAMES.get(resp.status, hex(resp.status)))

    def set_custom_frame(self, colors13):
        """Enter custom-frame (draw) mode, then send the whole 1x13 row (standard order:
        set_custom_effect -> set_key_row)."""
        if len(colors13) != P.MATRIX_COLS:
            raise ValueError("need %d colors" % P.MATRIX_COLS)
        resp = self.xact(P.effect_custom_mode())
        if resp.status != P.STATUS_OK:
            raise RazerError(resp.status, "custom mode not accepted (status=0x%02x)" % resp.status)
        self.call(P.custom_frame(0, 0, P.MATRIX_COLS - 1, colors13))
        return True
