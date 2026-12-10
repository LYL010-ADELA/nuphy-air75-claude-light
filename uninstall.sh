#!/usr/bin/env bash
# Remove the hooks and the receiver, and put your own lighting back.
# Leaves this folder (and state/, with your lighting backups) in place.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
LABEL="local.nuphy-air75-light.receiver"

if [ -x "$DIR/.venv/bin/python" ]; then
  "$DIR/.venv/bin/python" "$DIR/hooks_config.py" uninstall \
    "\"$DIR/.venv/bin/python\" \"$DIR/nuphy_light.py\" hook"
  "$DIR/.venv/bin/python" "$DIR/nuphy_light.py" restore || true
fi
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null && echo "receiver stopped" || true
rm -f "$HOME/Library/LaunchAgents/$LABEL.plist"
rm -f "$DIR/state/last_state" "$DIR/state/sessions.json"
echo "Uninstalled. On servers: ssh YOUR_SERVER 'bash -s -- uninstall' < server_install.sh"
echo "and remove the RemoteForward line from ~/.ssh/config."
