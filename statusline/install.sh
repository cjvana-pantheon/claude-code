#!/bin/bash
# Install the status line for the current user.
#   ./install.sh               copy statusline.py to ~/.claude/statusline.py and point
#                              the statusLine setting in ~/.claude/settings.json at it
#   ./install.sh --link        symlink instead of copying, so edits here go live
#   ./install.sh --auto-sync   also install a launchd agent that refreshes the
#                              server-side spend every 15 minutes (see README)
#   ./install.sh --remove-auto-sync   remove that agent
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
target="$HOME/.claude/statusline.py"
settings="$HOME/.claude/settings.json"
label="local.claude-statusline.usage-sync"
plist="$HOME/Library/LaunchAgents/$label.plist"
link=0 auto_sync=0
for arg in "$@"; do
  case "$arg" in
    --link) link=1 ;;
    --auto-sync) auto_sync=1 ;;
    --remove-auto-sync)
      launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
      rm -f "$plist"
      echo "Removed $label"
      exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

python="$(command -v python3 || true)"
[ -n "$python" ] || { echo "python3 not found" >&2; exit 1; }
command -v jq >/dev/null || { echo "jq not found" >&2; exit 1; }

mkdir -p "$HOME/.claude/statusline-state/sessions"
if [ "$link" = 1 ]; then
  ln -sf "$here/statusline.py" "$target"
else
  cp "$here/statusline.py" "$target"
fi
chmod +x "$here/statusline.py"

[ -f "$settings" ] || echo '{}' > "$settings"
cp "$settings" "$settings.bak.$(date +%Y%m%d%H%M%S)"
tmp="$(mktemp "$settings.XXXXXX")"
jq --arg c "$python -I $target" \
  '.statusLine = {type: "command", command: $c, refreshInterval: 30}' "$settings" > "$tmp"
mv "$tmp" "$settings"
echo "Installed. statusLine -> $python -I $target"

if [ "$auto_sync" = 1 ]; then
  claude_bin="$(command -v claude || true)"
  [ -n "$claude_bin" ] || { echo "claude not found on PATH" >&2; exit 1; }
  mkdir -p "$HOME/Library/LaunchAgents"
  cat > "$plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/perl</string><string>-e</string><string>alarm 120; exec @ARGV</string>
    <string>$claude_bin</string><string>-p</string><string>/usage</string><string>--safe-mode</string>
    <string>--model</string><string>haiku</string><string>--no-session-persistence</string>
  </array>
  <key>WorkingDirectory</key><string>$HOME/.claude/statusline-state</string>
  <key>StartInterval</key><integer>900</integer>
  <key>RunAtLoad</key><true/>
  <key>ProcessType</key><string>Background</string>
  <key>LowPriorityIO</key><true/>
  <key>StandardInPath</key><string>/dev/null</string>
  <key>StandardOutPath</key><string>/dev/null</string>
  <key>StandardErrorPath</key><string>$HOME/.claude/statusline-state/usage-sync.log</string>
</dict>
</plist>
EOF
  plutil -lint "$plist" >/dev/null
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$plist"
  echo "Auto-sync installed: $label runs '$claude_bin -p /usage' every 15 minutes"
fi
