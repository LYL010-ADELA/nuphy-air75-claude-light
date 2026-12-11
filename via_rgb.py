"""
Status light on a QMK/VIA keyboard with an RGB matrix (tested: Keychron Q11).

Talks VIA's custom-value commands over the raw HID interface (usage page
0xff60, 32-byte reports):

  07 ch id data…   set value        08 ch id   get value        09 ch  save
  channel 3 = rgb_matrix; value 1 brightness, 2 effect, 3 speed, 4 colour (hue, sat)

Set values apply at once but are NOT written to EEPROM (that needs the save
command, which this module never sends). So status changes cause no flash
wear, and unplugging the keyboard brings back your own lighting.

These keyboards have one RGB matrix, not a separate side light, so the two
questions the NuPhy answers with two lights are shown as colour and motion:
  colour     does any agent need me?    (the side-light state)
  breathing  is anything still running? (solid once everything has stopped)
"""
from __future__ import annotations

import json
from pathlib import Path

import hid

KNOWN = {(0x3434, 0x01E0): "Keychron Q11"}
RAW_USAGE_PAGE, RAW_USAGE = 0xFF60, 0x61
CH_RGB_MATRIX = 3
BRIGHTNESS, EFFECT, SPEED, COLOR = 1, 2, 3, 4
EFFECT_SOLID, EFFECT_BREATHING = 1, 2      # VIA's RGB matrix effect list: 0 off, 1 solid, 2 breathing
HUES = {"blue": 170, "green": 85, "red": 0, "orange": 7,  "yellow": 43, "magenta": 213}
STATE_HUE = {"running": "blue", "waiting": "orange", "done": "green", "error": "red"}
MIN_BRIGHTNESS = 160


def devices():
    return [d for d in hid.enumerate()
            if (d["vendor_id"], d["product_id"]) in KNOWN
            and d["usage_page"] == RAW_USAGE_PAGE and d["usage"] == RAW_USAGE]


class Via:
    def __init__(self, info):
        self.info = info
        self.key = f"{info['vendor_id']:04x}:{info['product_id']:04x}"
        self.h = hid.device()
        self.h.open_path(info["path"])

    def close(self):
        self.h.close()

    def cmd(self, *data: int) -> bytes:
        self.h.write([0] + list(data) + [0] * (32 - len(data)))
        reply = bytes(self.h.read(32, 500))
        if not reply or reply[0] == 0xFF:
            raise IOError(f"{KNOWN[(self.info['vendor_id'], self.info['product_id'])]}: "
                          f"VIA command {data[:3]} not handled")
        return reply

    def get(self, value_id: int) -> bytes:
        return self.cmd(0x08, CH_RGB_MATRIX, value_id)[3:]

    def set(self, value_id: int, *data: int) -> None:
        self.cmd(0x07, CH_RGB_MATRIX, value_id, *data)

    def read(self) -> dict:
        return {"brightness": self.get(BRIGHTNESS)[0], "effect": self.get(EFFECT)[0],
                "speed": self.get(SPEED)[0], "hue": self.get(COLOR)[0], "sat": self.get(COLOR)[1]}

    def apply(self, s: dict) -> None:
        # QMK ignores colour/brightness changes while the matrix is off
        # (effect 0), so switch it on first and, when restoring "off", last.
        if s["effect"]:
            self.set(EFFECT, s["effect"])
        else:
            self.set(EFFECT, EFFECT_SOLID)
        self.set(COLOR, s["hue"], s["sat"])
        self.set(SPEED, s["speed"])
        self.set(BRIGHTNESS, s["brightness"])
        if not s["effect"]:
            self.set(EFFECT, 0)


def _base_file(state_dir: Path) -> Path:
    return state_dir / "via_base.json"


def backup(state_dir: Path, force: bool = False) -> list[str]:
    """Remember each connected keyboard's own lighting (once, unless forced)."""
    f = _base_file(state_dir)
    base = json.loads(f.read_text()) if f.exists() else {}
    done = []
    for info in devices():
        k = Via(info)
        try:
            if force or k.key not in base:
                base[k.key] = k.read()
                done.append(f"{k.key} {base[k.key]}")
        finally:
            k.close()
    state_dir.mkdir(exist_ok=True)
    f.write_text(json.dumps(base, indent=1))
    return done


def show(state_dir: Path, back: str | None, side: str | None) -> int:
    """Show a combined state; back/side None = restore. Returns keyboards written."""
    f = _base_file(state_dir)
    base = json.loads(f.read_text()) if f.exists() else {}
    n = 0
    for info in devices():
        k = Via(info)
        try:
            own = base.get(k.key)
            if own is None:                       # never seen: remember first
                own = base[k.key] = k.read()
                f.write_text(json.dumps(base, indent=1))
            if side is None:
                k.apply(own)
            else:
                k.apply({"effect": EFFECT_BREATHING if back == "running" else EFFECT_SOLID,
                         "hue": HUES[STATE_HUE[side]], "sat": 255,
                         "speed": own["speed"] or 128,
                         "brightness": max(own["brightness"], MIN_BRIGHTNESS)})
            n += 1
        finally:
            k.close()
    return n
