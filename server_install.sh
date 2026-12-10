#!/usr/bin/env bash
# Run ON A REMOTE MACHINE where Claude Code runs (e.g. via VS Code Remote-SSH):
#
#   ssh YOUR_SERVER 'bash -s -- TOKEN' < server_install.sh       install
#   ssh YOUR_SERVER 'bash -s -- uninstall' < server_install.sh   remove
#
# TOKEN is printed by `./install.sh --receiver` on your Mac (or
# `receiver-env/bin/python3 receiver.py token`). The installed hook,
# ~/.claude/nuphy_forward.py, POSTs each Claude Code event to 127.0.0.1:PORT,
# which an SSH `RemoteForward PORT 127.0.0.1:PORT` carries back to the
# receiver on your Mac. For `Stop` it first checks the session transcript (it
# only exists here) to tell "finished" from "ended on a question for you".
# When the tunnel is down the hook fails at once and silently; Claude Code is
# never blocked. Needs python3. Re-running is safe.
set -euo pipefail
ARG="${1:-}"
PORT="${NUPHY_PORT:-47575}"
[ -n "$ARG" ] || { echo "usage: ssh HOST 'bash -s -- TOKEN|uninstall' < server_install.sh" >&2; exit 1; }
command -v python3 >/dev/null || { echo "python3 is required" >&2; exit 1; }

S="$HOME/.claude/settings.json"
FWD="$HOME/.claude/nuphy_forward.py"
mkdir -p "$HOME/.claude"
[ -f "$S" ] || echo '{}' > "$S"
cp "$S" "$S.bak-nuphy-$(date +%Y%m%d-%H%M%S)"

if [ "$ARG" != "uninstall" ]; then
  umask 077
  cat > "$FWD" <<'PY'
#!/usr/bin/env python3
"""Forward a Claude Code hook event to the NuPhy receiver on your Mac."""
import json
import os
import sys
import urllib.request

TOKEN = "@TOKEN@"
PORT = @PORT@
TAIL_BYTES = 4 << 20


# Same as turn_check.turn_waits_for_user in the repository; keep in sync.
def turn_waits_for_user(transcript_path: str) -> bool:
    with open(transcript_path, "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - TAIL_BYTES))
        lines = f.read().decode("utf-8", "replace").splitlines()
    last_text = None
    for line in reversed(lines):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("isSidechain") or e.get("type") not in ("user", "assistant"):
            continue
        content = (e.get("message") or {}).get("content")
        if e["type"] == "user":
            if e.get("isMeta"):
                continue
            if isinstance(content, list) and any(b.get("type") == "tool_result" for b in content):
                continue
            break                                   # the user's prompt: start of this turn
        for block in reversed(content if isinstance(content, list) else []):
            if block.get("type") == "tool_use" and block.get("name", "").endswith("__wrap_up"):
                return bool((block.get("input") or {}).get("ask"))
            if block.get("type") == "text" and last_text is None and block.get("text", "").strip():
                last_text = block["text"]
    if not last_text:
        return False
    return last_text.rstrip().rstrip("*_`>)）」』\"' \n").endswith(("?", "？"))


def main() -> None:
    try:
        ev = json.load(sys.stdin)
    except ValueError:
        return
    if ev.get("hook_event_name") == "Stop":
        try:
            ev["nuphy_waiting"] = turn_waits_for_user(ev.get("transcript_path") or "")
        except Exception:
            pass
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT}/hook", data=json.dumps(ev).encode(),
        headers={"Content-Type": "application/json", "X-Nuphy-Token": TOKEN})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never via a proxy
    try:
        opener.open(req, timeout=2).read()
    except Exception:
        pass


if __name__ == "__main__":
    main()
PY
  python3 - "$FWD" "$ARG" "$PORT" <<'PY'
import sys
p, token, port = sys.argv[1:]
s = open(p).read().replace("@TOKEN@", token).replace("@PORT@", port)
open(p, "w").write(s)
PY
else
  rm -f "$FWD"
fi

python3 - "$S" "$ARG" "$FWD" "$PORT" <<'PY'
import json, sys
path, arg, fwd, port = sys.argv[1:]
markers = ("nuphy_forward.py", f"127.0.0.1:{port}/hook")   # current and older versions
events = ["UserPromptSubmit", "PreToolUse", "PostToolUse", "PermissionRequest",
          "Notification", "Stop", "StopFailure", "Interrupt", "SessionEnd"]
d = json.load(open(path))
hooks = d.setdefault("hooks", {})
for ev in list(hooks):
    groups = hooks[ev]
    for g in groups:
        g["hooks"] = [h for h in g.get("hooks", [])
                      if not any(m in h.get("command", "") for m in markers)]
    groups = [g for g in groups if g.get("hooks")]
    if groups:
        hooks[ev] = groups
    else:
        del hooks[ev]
if arg != "uninstall":
    cmd = f'python3 "{fwd}"'
    for ev in events:
        hooks.setdefault(ev, []).append({"hooks": [{"type": "command", "command": cmd, "timeout": 5}]})
if not hooks:
    del d["hooks"]
json.dump(d, open(path, "w"), indent=2, ensure_ascii=False)
print(("removed hooks from " if arg == "uninstall" else "hooks installed in ") + path)
PY
if [ "$ARG" != "uninstall" ]; then
  python3 -c "import urllib.request as u; print('tunnel check:', u.build_opener(u.ProxyHandler({})).open('http://127.0.0.1:$PORT/health', timeout=3).read().decode())" \
    2>/dev/null || echo "tunnel check: not reachable yet (reconnect SSH with RemoteForward)"
fi
