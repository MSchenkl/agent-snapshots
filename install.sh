#!/bin/zsh
# Installs Agent Snapshots for the current user. Nothing outside the home folder is touched.
#
#   ./install.sh          copy the program and the app logic to
#                         ~/Library/Application Support/Agent Snapshots
#                         and build ~/Applications/Agent Snapshots.app if it is missing
#   ./install.sh --app    also rebuild the app (afterwards switch Accessibility for
#                         "Agent Snapshots" off and on again in System Settings)
#
# Updating: pull the repository and run ./install.sh again. The app is left alone,
# so it keeps its permissions.
set -e
SRC="${0:A:h}"
DEST="$HOME/Library/Application Support/Agent Snapshots"
APP="$HOME/Applications/Agent Snapshots.app"

if ! /usr/bin/python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then
  echo "Python 3.9 or newer is needed at /usr/bin/python3. Install it with: xcode-select --install" >&2
  exit 1
fi

mkdir -p "$DEST/snapshots"
rm -rf "$DEST/agentsnap"
cp -R "$SRC/agentsnap" "$DEST/agentsnap"
find "$DEST/agentsnap" -name '__pycache__' -type d -prune -exec rm -rf {} +
cp "$SRC/agent_snapshots.py" "$DEST/agent_snapshots.py"
chmod +x "$DEST/agent_snapshots.py"
/usr/bin/osacompile -o "$DEST/app.scpt" "$SRC/app.applescript"
echo "Program installed: $DEST"

# Snapshots of the former version lived in a folder next to the program.
if [ -d "$SRC/snapshots" ]; then
  for f in "$SRC"/snapshots/*.json(N); do
    [ -e "$DEST/snapshots/${f:t}" ] || cp "$f" "$DEST/snapshots/"
  done
fi

if [ "$1" != "--app" ] && [ -d "$APP" ]; then
  echo "App left unchanged: $APP"
  exit 0
fi

mkdir -p "$HOME/Applications"
rm -rf "$APP"
/usr/bin/osacompile -o "$APP" "$SRC/launcher.applescript"
ICNS="$SRC/icon/AgentSnapshots.icns"
PLIST="$APP/Contents/Info.plist"
if [ -f "$ICNS" ]; then
  cp "$ICNS" "$APP/Contents/Resources/applet.icns"
  rm -f "$APP/Contents/Resources/Assets.car"
  /usr/libexec/PlistBuddy -c "Delete :CFBundleIconName" "$PLIST" 2>/dev/null || true
fi
/usr/libexec/PlistBuddy -c "Set :CFBundleName Agent Snapshots" "$PLIST" 2>/dev/null || true
/usr/libexec/PlistBuddy -c "Add :CFBundleIdentifier string io.github.agent-snapshots" "$PLIST" 2>/dev/null \
  || /usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier io.github.agent-snapshots" "$PLIST"
/usr/libexec/PlistBuddy -c "Add :NSAppleEventsUsageDescription string 'Agent Snapshots reads and opens terminal windows.'" "$PLIST" 2>/dev/null || true
codesign --force --deep --sign - "$APP" 2>/dev/null || true
touch "$APP"
echo "App built: $APP"
echo "Drag it to the Dock. To restore tabs in Apple Terminal, allow it under"
echo "System Settings > Privacy & Security > Accessibility."
