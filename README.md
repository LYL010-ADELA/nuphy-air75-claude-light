# NuPhy Air75 (V1) / Keychron Q11 × Claude Code status light

English | [简体中文](README.zh-CN.md)

Turn the backlight and side light bar of an **original NuPhy Air75** into a status light for [Claude Code](https://claude.com/claude-code) agents. You can see at a glance whether an agent is working, waiting for you, finished, or failed, even across several sessions and remote machines.

The two lights answer two different questions:

- **Side light bar: does any agent need me?** Orange if one is waiting for you, red if one failed, green if one has finished, blue if they are all still working.
- **Backlight: is anything still working?** Blue breathing while any agent runs. Once none is running, it shows the same colour as the side light. If an agent is blocked waiting for your approval, the whole keyboard turns orange.

| Situation | Backlight | Side light |
|---|---|---|
| All agents running | blue, breathing | blue |
| One finished, others still running | blue, breathing | **green** |
| One failed, others still running | blue, breathing | **red** |
| One waiting for your approval or answer | **orange** | **orange** |
| All finished | green | green |
| No sessions left | your own lighting | off |

| Session state | Claude Code hook events |
|---|---|
| Running | `UserPromptSubmit`, `PreToolUse`, `PostToolUse` |
| **Waiting for you** | `PermissionRequest`, `Notification` of type `permission_prompt`, or a `Stop` whose turn ended on a question (see below) |
| Error | `StopFailure` |
| Done | `Stop`, `Interrupt` |
| Session gone | `SessionEnd` |

The keyboard side is built on the reverse-engineering work of [**nupsi**](https://github.com/apelleti/nupsi) by apelleti, which decoded the RGB lighting protocol from the official NuPhy Console, and of [**nudelta**](https://github.com/donn/nudelta) by Mohamed Gaber, which nupsi is ported from and which first reverse-engineered these keyboards' USB protocol. Without their work this project would not exist. See [Credits](#credits--license).

It works with Claude Code in the terminal, in the desktop app, and in the VS Code extension, because they all read `~/.claude/settings.json`. Claude Code on remote machines (for example VS Code Remote-SSH) is supported through an SSH tunnel.

## Compatibility

- **Keyboards:** a Keychron Q11 (see [below](#keychron-q11-and-other-via-keyboards)), and the original NuPhy Air75 (V1), USB ID `05ac:024f`, stock firmware. Tested on firmware 0x0119. The Air75 V2 and V3 use different firmware and are **not** supported. (For the V3, see NuPhy's own Air75-V3-RGB-Lab.)
- **Connection:** USB cable, with the switch in wired mode. Over Bluetooth the keyboard can't be reached, so the hooks do nothing (silently). When you plug a keyboard back in, it shows the current status at the next hook event, or within a minute if the receiver is installed. Nothing to run.
- **OS:** macOS (tested on Apple Silicon). Python 3.8 or newer.

> Unofficial. This project uses reverse-engineered vendor commands and has no affiliation with NuPhy. Use it at your own risk. If anything looks wrong, `nuphy_light.py restore` or NuPhy's own software puts your lighting back.

## Install

```bash
git clone https://github.com/LYL010-ADELA/nuphy-air75-claude-light.git
cd nuphy-air75-claude-light
./install.sh
```

With the keyboard plugged in by cable, `install.sh` does three things:

1. Creates `.venv/` and installs [`hidapi`](https://pypi.org/project/hidapi/).
2. Saves your current lighting to `state/`, so it can be restored later.
3. Adds one hook command to the events listed above in `~/.claude/settings.json`. Your other settings and hooks are kept, and the file is backed up first.

After that, send a message in any Claude Code session and the keyboard turns blue.

If a hook can't open the keyboard (look for `FAILED` in `state/log.txt`), give the app that runs Claude Code (Terminal, iTerm, VS Code, …) access under **System Settings → Privacy & Security → Input Monitoring**, then restart it.

## Several sessions at once

Each session's latest state is stored in `state/sessions.json`, and the keyboard combines them:

- **Side light:** waiting > error > done > running. A session that has stopped is your turn, so it outranks the ones still working.
- **Backlight:** waiting > running > the same as the side light.

So when one agent finishes while another keeps working, the side light turns green and the backlight stays blue. You can see that something needs you even if the finished agent's question didn't end with a question mark. A finished session stays green until you send it a new message or close it, or for **1 hour** at most. After that it times out, so the light doesn't stay on and waste power.

Timeouts, counted from a session's last event:

| Session state | Times out after |
|---|---|
| Done | 1 h |
| Error | 1 h |
| Ended its turn on a question for you | 12 h |
| Running, or blocked on a permission prompt (probably crashed) | 2 h |

When no session is left, your own lighting comes back, except that the NuPhy's side light is switched off to save power. On a Q11 whose lighting was off, that means off. (Set `IDLE_SIDE_OFF = False` in `nuphy_light.py` to keep your side light effect. `nuphy_light.py restore` and `uninstall.sh` always bring back your full original lighting.) Timeouts are applied on every hook event and, if the receiver is installed (`./install.sh --receiver`), also once a minute. That way an idle machine still goes dark. The check only reads one small file, and the keyboard is written only when something changes.

To see what each session is doing:

```bash
.venv/bin/python nuphy_light.py status
```

The keyboard is only written when the combined state changes.

## "Finished" vs. "asking you something"

Claude Code fires the same `Stop` event when an agent has finished and when it ends its turn by asking you something. To tell them apart, `turn_check.py` reads the end of the session transcript:

- If the turn called the Claude desktop app's wrap-up tool (the next-step box with buttons), the turn is waiting exactly when that box asks a question.
- Otherwise, the turn is waiting if its last text ends with `?` or `？`.

This check is a heuristic. A reply that merely ends by quoting a question will also turn the light orange.

## Keychron Q11 (and other VIA keyboards)

A Keychron Q11 plugged in by USB is driven at the same time as the NuPhy, by the same hooks. No extra setup is needed. It uses QMK's documented VIA protocol on the raw HID interface (usage page `0xff60`), so no reverse-engineering is involved.

The Q11 has one RGB matrix and no side light, so it shows the same two answers in a different way:

- **Colour = does any agent need me?** This follows the NuPhy's side light: orange > red > green > blue.
- **Breathing = is anything still running?** The light breathes while an agent is working, and is solid once everything has stopped.

| Situation | Q11 |
|---|---|
| All agents running | blue, breathing |
| One finished, others still running | **green, breathing** |
| One waiting for your approval or answer | **orange, solid** |
| All finished | green, solid |
| No sessions left | your own lighting |

The changes are applied live and never saved to the keyboard's EEPROM, because the script never sends VIA's save command. So status changes cause no flash wear, and unplugging the keyboard brings back your own lighting. The first time the script sees the keyboard, it records your lighting in `state/via_base.json` and uses that to restore it.

**Other QMK/VIA keyboards with an RGB matrix** should work too. Add the keyboard's USB vendor and product ID to `KNOWN` in `via_rgb.py`. This assumes the firmware's VIA effect list starts with 0 off, 1 solid colour, 2 breathing, as it does on the Q11. Only the Q11 has been tested.

## Remote machines (VS Code Remote-SSH, ssh)

Claude Code on a server can't reach your USB keyboard, so its hooks send each event back through an SSH tunnel to a small receiver on your Mac.

```
server: Claude Code hook (nuphy_forward.py) ──▶ 127.0.0.1:47575 ══ SSH RemoteForward ══▶ Mac: receiver.py ──▶ keyboard
```

1. **On the Mac:** `./install.sh --receiver`
   - This starts `receiver.py` as a launchd agent. It listens on `127.0.0.1:47575` only, needs a shared token, and accepts nothing but hook events.
   - It runs on its own copy of Python. Grant that copy **Input Monitoring** (the script opens the settings and selects the file in Finder), then restart the receiver. The command is printed by the script.
2. **In `~/.ssh/config` on the Mac**, add a line to each server you use:
   ```
   Host my-server
     RemoteForward 47575 127.0.0.1:47575
   ```
3. **Install the hooks on each server** (needs `python3` there), using the token that step 1 printed:
   ```bash
   ssh my-server 'bash -s -- TOKEN' < server_install.sh
   ```
4. **Open a new SSH connection.** The forward only applies to newly opened connections, and VS Code reuses its existing one (Reload Window is not enough). Run **Remote-SSH: Kill Local Connection Server** from the Command Palette, or close the remote window, then reconnect.

To check the setup:

- On the server, `curl -s http://127.0.0.1:47575/health` should print `{"ok":true}`.
- On the Mac, `nuphy_light.py status` should list sessions whose IDs start with `remote:`.

While the tunnel is down (VPN off, laptop asleep), the server's hooks fail immediately and silently. Nothing retries in the background.

## Commands

```bash
.venv/bin/python nuphy_light.py list                    # HID interfaces of the keyboard
.venv/bin/python nuphy_light.py backup                  # save current lighting as the restore point
.venv/bin/python nuphy_light.py set orange --effect 1 --side orange
.venv/bin/python nuphy_light.py restore                 # back to the saved lighting
.venv/bin/python nuphy_light.py status                  # per-session states
touch state/paused                                      # pause hook writes (rm to resume)
```

If you change your lighting with NuPhy's software, run `backup` again so that the restore step brings back your new settings. Every backup is also kept in `state/*.orig-*.bin`.

You can change the colours and effects in `HOOK_STATES` in `nuphy_light.py`. Effects: 1 static, 2 breathing. Side light colours: red, green, blue, yellow, magenta, orange.

## Uninstall

```bash
./uninstall.sh                                                # hooks, receiver, restores your lighting
ssh my-server 'bash -s -- uninstall' < server_install.sh      # per server
```

Then remove the `RemoteForward` line from `~/.ssh/config`.

## How it works (protocol notes)

The keyboard is driven through HID feature reports on the vendor interface (usage page `0xff00`). The base protocol comes from [nupsi](https://github.com/apelleti/nupsi), which reverse-engineered the official NuPhy Console. The rest was worked out on firmware 0x0119.

- **Read config:** send `05 83 b6 00 00 00`, then GET report `0x06` (262 bytes).
- **Read frame:** send `05 88 b8 00 00 00`, then GET report `0x06` (1032 bytes).
- **Write:** `HS_CONFIG`, `HS_FRAME`, then the frame (header `06 08 b8 00 40 00 00 00`), then the config (header `06 03 b6 00 … 01 …`). The bodies are what the keyboard itself returned, zero-padded to 1032 bytes.
- **Config:** two settings blocks (`5a a5 03 03 …`) at bytes 14 and 137, one for each Mac/Win switch position.
  - `block+7`: effect ID (1 static, 2 breathing, 12 reaction, …)
  - `block+24+2·(effect−1)`: `[colour index 0–6 (7 = rainbow), speed<<4 | brightness]`
  - Side light: `block+16` mode (0 off, 1 rainbow flow, 2 colour-cycling breathing, 3 static), `block+17` colour index (0 red, 1 green, 2 blue, 3 yellow, 4 magenta, 6 orange), `block+20` brightness (0 = off)
- **Frame:** after an 8-byte header, a table of 48 groups × 7 RGB colours. The group number is `switch_position·24 + effect`, and the first colour of the group is the one used.
- **macOS:** hidapi opens devices exclusively by default, which a keyboard refuses. The script calls `hid_darwin_set_open_exclusive(0)`.

`poke.py` and `snap.py` are the small helpers used to map these bytes:

- `poke.py 16=3 17=2` patches `block+16` and `block+17` in both blocks.
- `snap.py NAME` takes a snapshot, and `snap.py diff A B` compares two.

## Caveats

- The transcript format used by `turn_check.py` is internal to Claude Code and may change. If it does, a finished turn simply shows green.
- Each state change writes the keyboard's settings, which are probably stored in flash. Writes only happen when the combined state changes, but if you run many short agent turns all day, keep flash wear in mind.
- The hooks run synchronously, with a 5 s timeout. A write takes about 0.3 s.

## Credits & license

This project stands on two earlier reverse-engineering efforts:

- [**nupsi**](https://github.com/apelleti/nupsi) by apelleti decoded the Air75's RGB lighting protocol from a USB capture of the official NuPhy Console ([`util/nuphy-console-notes.md`](https://github.com/apelleti/nupsi/blob/main/util/nuphy-console-notes.md)). This project reuses its findings directly:
  - the request/get read and the write sequence, with its headers and timings
  - the colour offset 533 in the frame and the effect ID at config byte 144
  - the effect ID list
  - the firmware behaviour notes (prime read before writing, settle after)
- [**nudelta**](https://github.com/donn/nudelta) by Mohamed Gaber first reverse-engineered these keyboards' USB protocol. nupsi is a port of it.

What this project adds on top:

- the two config blocks
- the per-effect colour index and brightness bytes
- the frame's colour table layout
- the side light bar bytes
- the macOS non-exclusive open
- the Claude Code integration

These findings were shared back with nupsi in [apelleti/nupsi#1](https://github.com/apelleti/nupsi/issues/1).

Licensed under the **GNU General Public License v3.0**, the same as nupsi and nudelta. See [LICENSE](LICENSE).

NuPhy® is a registered trademark of NuPhy Studio. This project is unofficial and not affiliated with NuPhy Studio. Claude and Claude Code are trademarks of Anthropic.

Built with Claude Code.
