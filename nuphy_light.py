#!/usr/bin/env python3
"""
Set the backlight colour of an ORIGINAL NuPhy Air75 (V1, USB 05ac:024f, stock
firmware) from the command line, and map Claude Code hook events to colours.

Protocol facts come from the nupsi project (github.com/apelleti/nupsi,
util/nuphy-console-notes.md, GPL-3.0), reverse-engineered from the official
NuPhy Console:
  1. feature report 05 83 b6 00 00 00   (request channel)
  2. feature report 05 88 b8 00 00 00   (request channel)
  3. feature report 06 08 b8 ... (1032 B) "frame":  R,G,B at byte 533
  4. feature report 06 03 b6 ... (1032 B) "config": effect id at byte 144
Works over USB (wired mode) only.

Commands:
  list                      show the keyboard's HID interfaces
  backup                    read current frame/config from the keyboard into state/
  set COLOR [--effect N] [--side NAME]
                            COLOR = name (red, green, ...) or rrggbb
  restore                   write the backed-up frame/config back
  hook                      read a Claude Code hook JSON on stdin, set state colour
  status                    show each Claude session's state and the combined one
  tick                      apply session timeouts now (the receiver does this every minute)
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import sys
import time
from pathlib import Path

import hid

import via_rgb
from turn_check import turn_waits_for_user

# hidapi on macOS seizes devices by default, which a keyboard refuses.
# Switch to shared (non-exclusive) opens via the symbol the extension exports.
if sys.platform == "darwin":
    import ctypes
    try:
        ctypes.CDLL(hid.__file__).hid_darwin_set_open_exclusive(0)
    except (OSError, AttributeError):
        pass

VID, PID = 0x05AC, 0x024F
HERE = Path(__file__).resolve().parent
STATE = HERE / "state"
REPORT_LEN = 1032
COLOR_OFFSET = 533
EFFECT_OFFSET = 144
HS_CONFIG = bytes([0x05, 0x83, 0xB6, 0, 0, 0])
HS_FRAME = bytes([0x05, 0x88, 0xB8, 0, 0, 0])
# Write headers, as captured from NuPhy Console by nupsi. A read returns the
# same body under a different header (06 83 b6 ... / 06 88 00 ...), so writes
# are built as: write header + the keyboard's own body, zero-padded to 1032.
FRAME_WRITE_HEAD = bytes.fromhex("0608b80040000000")
CONFIG_WRITE_HEAD = bytes.fromhex("0603b6000000000001000000000000")[:14]


def to_write(head: bytes, body_from_read: bytes) -> bytearray:
    buf = bytearray(REPORT_LEN)
    body = body_from_read[len(head):]
    buf[:len(head)] = head
    buf[len(head):len(head) + len(body)] = body[:REPORT_LEN - len(head)]
    return buf

COLORS = {
    "red": "ff0000", "green": "00ff00", "blue": "0000ff", "amber": "ffa000",
    "yellow": "ffff00", "purple": "a000ff", "cyan": "00ffff", "white": "ffffff",
    "orange": "ff5000", "off": "000000",
}

# Side light bar, per config block (found by probing on fw 0x0119):
#   block+16 mode (0 off, 1 rainbow flow, 2 colour-cycling breathing, 3 static)
#   block+17 colour index, block+20 brightness (0 = off, 5 as shipped)
SIDE_MODE, SIDE_COLOR, SIDE_BRIGHT = 16, 17, 20
SIDE_COLORS = {"red": 0, "green": 1, "blue": 2, "yellow": 3, "magenta": 4, "orange": 6}

# Claude Code hook event -> (backlight colour, effect, side light colour).
# Effects: 1 = Static, 2 = Breathing.
HOOK_STATES = {
    "running": ("0040ff", 2, "blue"),     # working
    "waiting": ("ff4000", 1, "orange"),   # needs your permission / answer
    "done":    ("00ff00", 1, "green"),    # finished, your turn
    "error":   ("ff0000", 1, "red"),      # the turn failed (API error etc.)
}


def log(msg: str) -> None:
    STATE.mkdir(exist_ok=True)
    with open(STATE / "log.txt", "a") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")


def interfaces():
    return [d for d in hid.enumerate(VID, PID)]


def open_device():
    """Open the collection that accepts the vendor feature reports.
    On macOS each top-level collection has its own path; try them in turn."""
    devs = interfaces()
    if not devs:
        raise SystemExit("Air75 (05ac:024f) not found. Plug in USB and set the switch to wired mode.")
    # Vendor-defined usage pages first.
    devs.sort(key=lambda d: (d["usage_page"] < 0xFF00, d["interface_number"]))
    errors = []
    for d in devs:
        h = hid.device()
        try:
            h.open_path(d["path"])
            h.send_feature_report(HS_CONFIG)
            return h, d
        except (OSError, IOError, ValueError) as e:
            errors.append(f"{d['usage_page']:#x}/{d['usage']:#x}: {e}")
            try:
                h.close()
            except Exception:
                pass
    raise SystemExit("No interface accepted the feature report:\n  " + "\n  ".join(errors)
                     + "\n(macOS: grant Input Monitoring to your terminal / Claude app.)")


def get_report(h) -> bytes:
    data = bytes(h.get_feature_report(0x06, REPORT_LEN + 1))
    return data[:REPORT_LEN]


def read_current(h):
    """Ask the keyboard for its current config and frame (request + get)."""
    h.send_feature_report(HS_CONFIG)
    time.sleep(0.03)
    config = get_report(h)
    h.send_feature_report(HS_FRAME)
    time.sleep(0.03)
    frame = get_report(h)
    return frame, config


def load_base():
    f, c = STATE / "frame.bin", STATE / "config.bin"
    if f.exists() and c.exists():
        return bytearray(f.read_bytes()), bytearray(c.read_bytes())
    raise SystemExit("No backup yet: run `nuphy_light.py backup` first (with the keyboard wired).")


def write(h, frame: bytes, config: bytes, write_config: bool = True) -> None:
    """The exact sequence nupsi validated on an Air75 (fw 0110)."""
    h.send_feature_report(HS_CONFIG)
    time.sleep(0.03)
    h.send_feature_report(HS_FRAME)
    time.sleep(0.03)
    h.send_feature_report(bytes(frame))
    time.sleep(0.03)
    if write_config:
        h.send_feature_report(bytes(config))
    time.sleep(0.15)


def parse_color(s: str) -> tuple[int, int, int]:
    s = COLORS.get(s.lower(), s).lstrip("#")
    if len(s) != 6:
        raise SystemExit(f"bad colour {s!r}")
    n = int(s, 16)
    return (n >> 16) & 255, (n >> 8) & 255, n & 255


# Layout inferred on this keyboard (fw 0x0119): the config holds two settings
# blocks (5a a5 ...) at 14 and 137, one per Mac/Win switch position, with the
# effect id at block+7 (bytes 21 and 144). The frame after its 8-byte header
# is a colour table of 48 groups x 7 RGB colours (21 B): group = mode*24 +
# effect, first colour = the one used. nupsi's byte 533 is mode 1, effect 1.
# Each block also has 2 bytes per effect at block+24+2*(effect-1):
# [colour index 0-6 into that effect's palette (7 = rainbow), speed<<4 | brightness].
CONFIG_BLOCKS = (14, 137)
CONFIG_EFFECT_OFFSETS = tuple(b + 7 for b in CONFIG_BLOCKS)
GROUP_BYTES, EFFECTS_PER_MODE = 21, 24


def param_offsets(effect: int):
    return [b + 24 + 2 * (effect - 1) for b in CONFIG_BLOCKS] if effect >= 1 else []


def color_offsets(effect: int):
    return [8 + GROUP_BYTES * (m * EFFECTS_PER_MODE + effect) for m in (0, 1)]


def set_color(rgb, effect: int | None, side: str | None = None) -> None:
    frame, config = load_base()
    if side is not None:
        for b in CONFIG_BLOCKS:
            config[b + SIDE_MODE] = 3
            config[b + SIDE_COLOR] = SIDE_COLORS[side]
            if config[b + SIDE_BRIGHT] == 0:
                config[b + SIDE_BRIGHT] = 5
    if effect is None:
        effect = config[CONFIG_EFFECT_OFFSETS[0]]
    for off in CONFIG_EFFECT_OFFSETS:
        config[off] = effect
    for off in color_offsets(effect):
        frame[off:off + 3] = bytes(rgb)
    for off in param_offsets(effect):
        config[off] = 0                      # single colour: palette slot 0
        if config[off + 1] & 0x0F == 0:      # keep brightness, but never 0
            config[off + 1] |= 0x04
    h, _ = open_device()
    try:
        write(h, frame, config)
    finally:
        h.close()


def cmd_list(_):
    for d in via_rgb.devices():
        print(f"VIA: {via_rgb.KNOWN[(d['vendor_id'], d['product_id'])]} "
              f"{d['vendor_id']:04x}:{d['product_id']:04x} fw={d['release_number']:#06x}")
    devs = interfaces()
    if not devs:
        print("NuPhy Air75: not found (keyboard must be wired over USB)")
    for d in devs:
        print(f"usage_page={d['usage_page']:#06x} usage={d['usage']:#06x} "
              f"iface={d['interface_number']} fw={d['release_number']:#06x} "
              f"product={d['product_string']!r} path={d['path']!r}")


def cmd_backup(_):
    for line in via_rgb.backup(STATE, force=True):
        print("VIA backup:", line)
    if not interfaces():
        print("NuPhy Air75 not connected; skipped")
        return
    h, d = open_device()
    try:
        frame, config = read_current(h)
    finally:
        h.close()
    print("interface:", f"{d['usage_page']:#x}/{d['usage']:#x}")
    print("config head:", config[:16].hex(" "), " effect byte:", config[EFFECT_OFFSET])
    print("frame  head:", frame[:16].hex(" "), " colour bytes:", frame[COLOR_OFFSET:COLOR_OFFSET + 3].hex())
    ok = (config[1:3] == b"\x83\xb6" and config[14:16] == b"\x5a\xa5"
          and frame[1] == 0x88 and len(frame) == REPORT_LEN and len(config) > EFFECT_OFFSET)
    if not ok:
        raise SystemExit("Unexpected response layout; NOT saving. Nothing was written to the keyboard.")
    frame = to_write(FRAME_WRITE_HEAD, frame)
    config = to_write(CONFIG_WRITE_HEAD, config)
    STATE.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for name, data in (("frame", frame), ("config", config)):
        (STATE / f"{name}.bin").write_bytes(data)
        (STATE / f"{name}.orig-{stamp}.bin").write_bytes(data)
    print("saved to", STATE)


def cmd_set(a):
    set_color(parse_color(a.color), a.effect, a.side)
    print("ok")


def cmd_restore(_):
    """Your full original lighting (side light included), e.g. for uninstall."""
    if interfaces():
        nuphy_restore(side_off=False)
    via_rgb.show(STATE, None, None)
    print("restored")


# When no Claude session is left, the NuPhy gets your own backlight back but
# its side light is switched off instead of left running, to save power.
IDLE_SIDE_OFF = True


def nuphy_restore(side_off: bool = IDLE_SIDE_OFF):
    frame, config = load_base()
    if side_off:
        for b in CONFIG_BLOCKS:
            config[b + SIDE_MODE] = 0
    h, _ = open_device()
    try:
        write(h, frame, config)
    finally:
        h.close()


# Several Claude sessions (desktop app, VS Code, terminal) share one keyboard:
# each session's latest state is kept in state/sessions.json. The two lights
# answer two questions:
#   side light  "does any session need me?"  waiting > error > done > running
#   backlight   "is anything still working?" waiting > running > (as the side)
# so a finished agent shows green on the side even while others keep running,
# and a session blocked on your approval turns the whole keyboard orange.
# Entries that stop sending events expire, so a crashed session cannot pin
# the light forever.
SIDE_PRIORITY = ("waiting", "error", "done", "running")
EXPIRE_S = {"waiting": 2 * 3600, "running": 2 * 3600, "error": 3600, "done": 3600}
ASKING_S = 12 * 3600   # a turn that ended on a question waits for you longer
# Expiry is applied on every hook event and, so that an idle keyboard still
# goes dark, once a minute by `tick` (the receiver runs it).


def load_sessions() -> dict:
    try:
        data = json.loads((STATE / "sessions.json").read_text())
    except Exception:
        return {}
    now = time.time()
    return {k: v for k, v in data.items()
            if now - v.get("ts", 0) < ((v.get("state") == "waiting" and v.get("ttl"))
                                       or EXPIRE_S.get(v.get("state"), 3600))}


def save_sessions(sessions: dict) -> None:
    tmp = STATE / "sessions.json.tmp"
    tmp.write_text(json.dumps(sessions, indent=1))
    tmp.replace(STATE / "sessions.json")


def combined_state(sessions: dict) -> str:
    """'BACK/SIDE' (e.g. 'running/done'), or 'restore' when no session is left."""
    states = {v["state"] for v in sessions.values()}
    if not states:
        return "restore"   # back to the user's own lighting
    side = next(s for s in SIDE_PRIORITY if s in states)
    back = "waiting" if "waiting" in states else "running" if "running" in states else side
    return f"{back}/{side}"


def show(combined: str) -> None:
    """Show a combined state on every connected keyboard (NuPhy Air75, VIA)."""
    back, side = (None, None) if combined == "restore" else combined.split("/")
    errors = []
    if interfaces():
        try:
            if side is None:
                nuphy_restore()
            else:
                color, effect, _ = HOOK_STATES[back]
                set_color(parse_color(color), effect, HOOK_STATES[side][2])
        except (SystemExit, Exception) as e:
            errors.append(f"NuPhy: {e}")
    try:
        via_rgb.show(STATE, back, side)
    except Exception as e:
        errors.append(f"VIA: {e!r}")
    if errors:
        raise SystemExit("; ".join(errors))


def cmd_status(_):
    sessions = load_sessions()
    for sid, v in sorted(sessions.items(), key=lambda kv: -kv[1]["ts"]):
        age = int(time.time() - v["ts"])
        print(f"{sid[:8]}  {v['state']:8} {age:6d}s ago  {v.get('cwd', '')}")
    print("combined (backlight/side):", combined_state(sessions))


def stop_waits_for_user(ev: dict) -> bool:
    """Remote forwarders send their own verdict; local sessions are checked here."""
    if "nuphy_waiting" in ev:
        return bool(ev["nuphy_waiting"])
    path = ev.get("transcript_path") or ""
    try:
        return os.path.isfile(path) and turn_waits_for_user(path)
    except Exception as e:
        log(f"transcript check failed: {e!r}")
        return False


def cmd_hook(_):
    try:
        ev = json.load(sys.stdin)
    except Exception:
        ev = {}
    handle_event(ev)


def handle_event(ev: dict) -> None:
    """Apply one Claude Code hook payload (local hook or forwarded by receiver.py)."""
    name = ev.get("hook_event_name", "")
    if (STATE / "paused").exists():   # touch state/paused to stop hook writes
        return
    if name in ("UserPromptSubmit", "PreToolUse", "PostToolUse"):
        state = "running"
    elif name == "PermissionRequest":
        state = "waiting"
    elif name == "StopFailure":
        state = "error"
    elif name == "Notification":
        # Only permission prompts mean "waiting for you"; ignore idle reminders.
        kind = ev.get("notification_type", "")
        msg = str(ev.get("message", "")).lower()
        if kind == "permission_prompt" or (not kind and "permission" in msg):
            state = "waiting"
        else:
            return
    elif name == "Stop" and stop_waits_for_user(ev):
        state = "waiting"                 # turn ended on a question for you
    elif name in ("Stop", "Interrupt"):
        state = "done"
    elif name == "SessionEnd":
        state = None                      # forget this session
    else:
        return
    sid = str(ev.get("session_id") or "unknown")
    STATE.mkdir(exist_ok=True)
    # One writer at a time, and only write when the combined state changes
    # (each config write may be committed to the keyboard's flash).
    with open(STATE / ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        sessions = load_sessions()
        if state is None:
            sessions.pop(sid, None)
        else:
            sessions[sid] = {"state": state, "ts": time.time(),
                             "cwd": ev.get("cwd", "")}
            if name == "Stop" and state == "waiting":   # idle, not stuck
                sessions[sid]["ttl"] = ASKING_S
        update(sessions, f"{name}[{sid[:8]}]")


def connected() -> str:
    """Which keyboards are plugged in, by HID path. The path changes on every
    reconnect (on macOS), so an unplug/replug is noticed even when the set of
    keyboards looks the same."""
    try:
        paths = [d["path"] for d in interfaces() if d["usage_page"] == 0xFF00]
        paths += [d["path"] for d in via_rgb.devices()]
    except Exception:
        return "?"
    return ",".join(sorted(p.decode(errors="replace") if isinstance(p, bytes) else str(p)
                           for p in paths))


def update(sessions: dict, label: str) -> None:
    """Save sessions and write the keyboards if the combined state changed or a
    keyboard was plugged in. Call with the lock held."""
    save_sessions(sessions)
    state = combined_state(sessions)
    last_file = STATE / "last_state"
    last = last_file.read_text().strip() if last_file.exists() else ""
    stamp = f"{state}|{connected()}"
    if stamp == last:
        return
    if last.split("|")[0] == state:
        label = "keyboard plugged in/out"
    label = f"{label} ({len(sessions)} sessions)"
    try:
        show(state)
        last_file.write_text(stamp)
        log(f"{label} -> {state}")
    except SystemExit as e:
        log(f"{label} -> {state} FAILED: {e}")
    except Exception as e:  # never break Claude Code
        log(f"{label} -> {state} ERROR: {e!r}")


def tick() -> None:
    """Drop expired sessions and update the lights (no hook event needed)."""
    if (STATE / "paused").exists() or not (STATE / "sessions.json").exists():
        return
    with open(STATE / ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        update(load_sessions(), "expiry")


def cmd_tick(_):
    tick()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    sub.add_parser("backup").set_defaults(fn=cmd_backup)
    s = sub.add_parser("set")
    s.add_argument("color")
    s.add_argument("--effect", type=int, default=None, help="1=Static 2=Breathing 12=Reaction ...")
    s.add_argument("--side", choices=sorted(SIDE_COLORS), default=None, help="also set the side light bar (static)")
    s.set_defaults(fn=cmd_set)
    sub.add_parser("restore").set_defaults(fn=cmd_restore)
    sub.add_parser("hook").set_defaults(fn=cmd_hook)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    sub.add_parser("tick").set_defaults(fn=cmd_tick)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
