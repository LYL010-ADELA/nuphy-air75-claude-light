#!/usr/bin/env bash
# Install the Claude Code status light for an original NuPhy Air75 (macOS).
#
#   ./install.sh              Python venv + Claude Code hooks + backup of your lighting
#   ./install.sh --receiver   also start the receiver for Claude Code running on
#                             remote machines (VS Code Remote-SSH etc.)
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
PY="${PYTHON:-python3}"
LABEL="local.nuphy-air75-light.receiver"

[ "$(uname)" = Darwin ] || echo "warning: only tested on macOS"

echo "==> Python environment"
"$PY" -m venv "$DIR/.venv"
"$DIR/.venv/bin/pip" install -q --upgrade pip
"$DIR/.venv/bin/pip" install -q -r "$DIR/requirements.txt"

echo "==> Backing up your current lighting (used to restore it when sessions end)"
if [ -f "$DIR/state/frame.bin" ]; then
  echo "    backup already exists, keeping it (run 'nuphy_light.py backup' to refresh)"
elif ! "$DIR/.venv/bin/python" "$DIR/nuphy_light.py" backup; then
  echo "    !! Could not read the keyboard. Connect it by USB cable in wired mode and run:"
  echo "       $DIR/.venv/bin/python $DIR/nuphy_light.py backup"
  echo "    The light does nothing until a backup exists."
fi

echo "==> Claude Code hooks"
"$DIR/.venv/bin/python" "$DIR/hooks_config.py" install \
  "\"$DIR/.venv/bin/python\" \"$DIR/nuphy_light.py\" hook"

if [ "${1:-}" = "--receiver" ]; then
  echo "==> Receiver for remote sessions"
  # launchd needs its own Input Monitoring grant. A copied (not symlinked)
  # interpreter keeps that grant limited to this one binary.
  REAL="$("$DIR/.venv/bin/python" -c 'import os, sys; print(os.path.realpath(sys.executable))')"
  "$REAL" -m venv --copies "$DIR/receiver-env"
  "$DIR/receiver-env/bin/pip" install -q -r "$DIR/requirements.txt"
  RPY="$DIR/receiver-env/bin/python3"
  mkdir -p "$DIR/state" "$HOME/Library/LaunchAgents"
  PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
  sed -e "s#@LABEL@#$LABEL#g" -e "s#@PYTHON@#$RPY#g" -e "s#@DIR@#$DIR#g" \
    "$DIR/launchd/receiver.plist.in" > "$PLIST"
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST"
  TOKEN="$("$RPY" "$DIR/receiver.py" token)"
  open "x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent" || true
  open -R "$RPY" || true
  cat <<EOF

    Grant Input Monitoring to the receiver's Python (it is selected in Finder):
      System Settings > Privacy & Security > Input Monitoring > + > $RPY
    then restart it:
      launchctl kickstart -k gui/\$(id -u)/$LABEL

    On each server, install the forwarding hooks (token is printed below):
      ssh YOUR_SERVER 'bash -s -- $TOKEN' < "$DIR/server_install.sh"
    and add to that host in ~/.ssh/config on this Mac:
      RemoteForward 47575 127.0.0.1:47575
EOF
fi

echo
echo "Done. Start a new Claude Code session (or send a message) and watch the keyboard."
