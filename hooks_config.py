#!/usr/bin/env python3
"""
Add or remove one hook command on the Claude Code events this project uses,
in ~/.claude/settings.json. Other settings and hooks are left untouched, and
the file is backed up next to itself before every change.

  hooks_config.py install   "COMMAND"
  hooks_config.py uninstall "COMMAND"
"""
import json
import shutil
import sys
import time
from pathlib import Path

EVENTS = ["UserPromptSubmit", "PreToolUse", "PostToolUse", "PermissionRequest",
          "Notification", "Stop", "StopFailure", "Interrupt", "SessionEnd"]


def main() -> None:
    if len(sys.argv) != 3 or sys.argv[1] not in ("install", "uninstall"):
        raise SystemExit(__doc__)
    action, cmd = sys.argv[1], sys.argv[2]
    path = Path.home() / ".claude" / "settings.json"
    path.parent.mkdir(exist_ok=True)
    data = json.loads(path.read_text()) if path.exists() else {}
    if path.exists():
        backup = path.with_name(f"settings.json.bak-nuphy-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(path, backup)
        print("backup:", backup)
    hooks = data.setdefault("hooks", {})
    for ev in EVENTS:
        groups = hooks.get(ev, [])
        if action == "install":
            if not any(h.get("command") == cmd for g in groups for h in g.get("hooks", [])):
                groups.append({"hooks": [{"type": "command", "command": cmd, "timeout": 5}]})
            hooks[ev] = groups
        else:
            for g in groups:
                g["hooks"] = [h for h in g.get("hooks", []) if h.get("command") != cmd]
            groups = [g for g in groups if g.get("hooks")]
            if groups:
                hooks[ev] = groups
            else:
                hooks.pop(ev, None)
    if not hooks:
        data.pop("hooks")
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)
    print(f"{action}ed hook on {len(EVENTS)} events in {path}")


if __name__ == "__main__":
    main()
