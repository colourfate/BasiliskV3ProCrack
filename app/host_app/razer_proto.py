"""Razer control protocol helpers for the patched Basilisk V3 Pro firmware.

Each command builder returns (class, id, args_bytes, data_size).
"""
from collections import namedtuple

Cmd = namedtuple("Cmd", "cls id args ds")

# ---- constants -------------------------------------------------------------------------------
REPORT_ID_RAZER = 2
REPORT_ID_RM = 3

STATUS_NEW = 0x00
STATUS_BUSY = 0x01
STATUS_OK = 0x02
STATUS_FAIL = 0x03
STATUS_TIMEOUT = 0x04
STATUS_UNSUPPORTED = 0x05
STATUS_NAMES = {
    STATUS_NEW: "new", STATUS_BUSY: "busy", STATUS_OK: "ok", STATUS_FAIL: "failure",
    STATUS_TIMEOUT: "timeout", STATUS_UNSUPPORTED: "not supported",
}

VARSTORE = 0x01
NOSTORE = 0x00

# LED ids
LED_ZERO = 0x00          # "all" (effect commands on Basilisk V3 Pro use this)
LED_SCROLL = 0x01        # scroll wheel lighting
LED_LOGO = 0x04          # logo lighting

DPI_MIN = 100
DPI_MAX = 30000          # max DPI accepted for this model
DPI_STAGES_MAX = 5
MATRIX_COLS = 13         # lighting matrix: 1 row x 13 columns

POLL_HZ_TO_CODE = {1000: 0x01, 500: 0x02, 125: 0x08}
POLL_CODE_TO_HZ = {v: k for k, v in POLL_HZ_TO_CODE.items()}

SCROLL_TACTILE = 0
SCROLL_FREESPIN = 1
SCROLL_NAMES = {SCROLL_TACTILE: "tactile", SCROLL_FREESPIN: "free-spin"}

RM_MIN = 1
RM_MAX = 12
RM_DEFAULT = 12


def rm_normalize(v):
    """Normalize the RM value: 0 or >12 -> 12."""
    v &= 0xFF
    return v if 1 <= v <= RM_MAX else RM_DEFAULT


# ---- report building / parsing ----------------------------------------------------------------
def xor_crc(rep90):
    c = 0
    for b in rep90[2:88]:
        c ^= b
    return c


def build_report(cls, cmd_id, args=b"", data_size=None, txn=0x1F):
    """90-byte Razer report (request)."""
    args = bytes(args)
    if data_size is None:
        data_size = len(args)
    if len(args) > 80:
        raise ValueError("args too long")
    rep = bytearray(90)
    rep[0] = 0
    rep[1] = txn & 0xFF
    rep[2] = 0
    rep[3] = 0
    rep[4] = 0
    rep[5] = data_size & 0xFF
    rep[6] = cls & 0xFF
    rep[7] = cmd_id & 0xFF
    rep[8:8 + len(args)] = args
    rep[88] = xor_crc(rep)
    rep[89] = 0
    return bytes(rep)


def make_request(cmd, txn=0x1F):
    """91-byte control request payload."""
    cls, cid, args, ds = cmd
    return bytes([REPORT_ID_RAZER]) + build_report(cls, cid, args, ds, txn)


Resp = namedtuple("Resp", "status txn data_size cls cmd args crc_ok raw")


def parse_response(r91):
    """Parse a 91-byte control response into Resp."""
    r = bytes(r91)
    if len(r) < 91:
        r = r + bytes(91 - len(r))
    rep = r[1:91]
    status = rep[0]
    txn = rep[1]
    ds = rep[5]
    cls = rep[6]
    cmd = rep[7]
    args = rep[8:88]
    crc_ok = (xor_crc(rep) == rep[88])
    return Resp(status, txn, ds, cls, cmd, args, crc_ok, rep)


# ---- class 0x00: device info / misc ------------------------------------------------------------
def fw_version_updater():
    """GetFWVersion: args[0..2] = major, minor, patch (e.g. 03 00 01)."""
    return Cmd(0x00, 0x87, bytes(8), 8)


def fw_version():
    """GetFirmwareVersion: args[0..1] = major, minor."""
    return Cmd(0x00, 0x81, bytes(2), 2)


def serial():
    return Cmd(0x00, 0x82, bytes(0x16), 0x16)


def device_mode_get():
    return Cmd(0x00, 0x84, bytes(2), 2)


def poll_rate_get():
    # response arg[0]: 0x01=1000 Hz, 0x02=500 Hz, 0x08=125 Hz
    return Cmd(0x00, 0x85, bytes(1), 1)


def poll_rate_set(hz):
    code = POLL_HZ_TO_CODE.get(int(hz))
    if code is None:
        raise ValueError("poll rate must be 125, 500 or 1000 Hz")
    return Cmd(0x00, 0x05, bytes([code]), 1)


# ---- class 0x02: scroll wheel controls --------------------------------------------------------
def scroll_mode_get():
    return Cmd(0x02, 0x94, bytes([VARSTORE, 0]), 2)          # resp args[1]: 0=tactile, 1=free-spin


def scroll_mode_set(mode):
    if mode not in (SCROLL_TACTILE, SCROLL_FREESPIN):
        raise ValueError("scroll mode must be 0 (tactile) or 1 (free-spin)")
    return Cmd(0x02, 0x14, bytes([VARSTORE, mode]), 2)


def scroll_accel_get():
    return Cmd(0x02, 0x96, bytes([VARSTORE, 0]), 2)


def scroll_accel_set(on):
    return Cmd(0x02, 0x16, bytes([VARSTORE, 1 if on else 0]), 2)


def smart_reel_get():
    return Cmd(0x02, 0x97, bytes([VARSTORE, 0]), 2)


def smart_reel_set(on):
    return Cmd(0x02, 0x17, bytes([VARSTORE, 1 if on else 0]), 2)


# ---- class 0x04: DPI -----------------------------------------------------------------------------
def dpi_get():
    return Cmd(0x04, 0x85, bytes([VARSTORE]) + bytes(6), 7)   # resp args[1..2]=x BE, args[3..4]=y BE


def _clamp_dpi(v):
    return max(DPI_MIN, min(DPI_MAX, int(v)))


def dpi_set(x, y):
    x = _clamp_dpi(x)
    y = _clamp_dpi(y)
    return Cmd(0x04, 0x05, bytes([VARSTORE, x >> 8, x & 0xFF, y >> 8, y & 0xFF, 0, 0]), 7)


def dpi_stages_get():
    # resp: args[1]=active stage (1-based), args[2]=count, then per stage 7 bytes:
    #       [stage#, x_hi, x_lo, y_hi, y_lo, 0, 0]
    return Cmd(0x04, 0x86, bytes([VARSTORE]) + bytes(0x25), 0x26)


def dpi_stages_set(active, stages):
    """stages: list of (dpi_x, dpi_y) tuples, 1..DPI_STAGES_MAX entries; active: 1-based index."""
    stages = [(_clamp_dpi(x), _clamp_dpi(y)) for x, y in stages]
    if not 1 <= len(stages) <= DPI_STAGES_MAX:
        raise ValueError("1..%d DPI stages supported" % DPI_STAGES_MAX)
    if not 1 <= active <= len(stages):
        raise ValueError("active stage out of range")
    args = bytearray(0x26)
    args[0] = VARSTORE
    args[1] = active
    args[2] = len(stages)
    off = 3
    for i, (x, y) in enumerate(stages):
        args[off + 0] = i + 1
        args[off + 1] = x >> 8
        args[off + 2] = x & 0xFF
        args[off + 3] = y >> 8
        args[off + 4] = y & 0xFF
        args[off + 5] = 0
        args[off + 6] = 0
        off += 7
    return Cmd(0x04, 0x06, bytes(args), 0x26)


# ---- class 0x0F: extended matrix lighting ------------------------------------------------------
def brightness_get(led):
    # resp args[2] = brightness
    return Cmd(0x0F, 0x84, bytes([VARSTORE, led & 0xFF, 0]), 3)


def brightness_set(led, brightness):
    b = max(0, min(255, int(brightness)))
    return Cmd(0x0F, 0x04, bytes([VARSTORE, led & 0xFF, b]), 3)


def _effect(args, ds):
    return Cmd(0x0F, 0x02, bytes(args), ds)


def effect_none(led=LED_ZERO):
    return _effect([VARSTORE, led, 0x00, 0, 0, 0], 6)


def effect_static(rgb, led=LED_ZERO):
    r, g, b = rgb
    return _effect([VARSTORE, led, 0x01, 0, 0, 0x01, r, g, b], 9)


def effect_spectrum(led=LED_ZERO):
    return _effect([VARSTORE, led, 0x03, 0, 0, 0], 6)


def effect_wave(direction=1, led=LED_ZERO):
    # direction 0..2, speed 0x28 (lower = faster)
    return _effect([VARSTORE, led, 0x04, max(0, min(2, int(direction))) & 0xFF, 0x28], 6)


def effect_reactive(speed, rgb, led=LED_ZERO):
    # speed 1..4
    r, g, b = rgb
    return _effect([VARSTORE, led, 0x05, 0, max(1, min(4, int(speed))) & 0xFF, 0x01, r, g, b], 9)


def effect_breath_single(rgb, led=LED_ZERO):
    r, g, b = rgb
    return _effect([VARSTORE, led, 0x02, 0x01, 0, 0x01, r, g, b], 9)


def effect_breath_random(led=LED_ZERO):
    return _effect([VARSTORE, led, 0x02, 0, 0, 0], 6)


def effect_custom_mode():
    # DRAW LED MATRIX frame mode (custom-frame lighting)
    return _effect([0x00, 0x00, 0x08, 0, 0, 0, 0, 0, 0, 0, 0, 0], 0x0C)


def custom_frame(row, start_col, stop_col, colors):
    """colors: sequence of (r,g,b) for columns start_col..stop_col. Returns (0x0F, 0x03) cmd."""
    n = (stop_col + 1 - start_col)
    if n <= 0 or len(colors) != n:
        raise ValueError("color count must equal stop-start+1")
    args = bytearray(0x47)
    args[2] = row & 0xFF
    args[3] = start_col & 0xFF
    args[4] = stop_col & 0xFF
    data = bytes([c for rgb in colors for c in rgb])
    if len(data) > 0x47 - 5:
        raise ValueError("too many colors for one frame")
    args[5:5 + len(data)] = data
    return Cmd(0x0F, 0x03, bytes(args), 0x47)


# ---- response decoders ---------------------------------------------------------------------------
def dec_fw_updater(args):
    return "%d.%02d.%02d" % (args[0], args[1], args[2])


def dec_serial(args):
    return args.split(b"\x00")[0].decode("ascii", "replace")
