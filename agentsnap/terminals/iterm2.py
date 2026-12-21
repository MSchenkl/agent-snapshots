"""iTerm2.

Windows and tabs are scriptable directly, so no Accessibility permission is needed.
Split panes are saved as separate entries and come back as extra tabs.
"""
import os

from .. import procs

NAME = "iterm2"
LABEL = "iTerm2"
LONG_LABEL = "iTerm2"
PROCESS = "iTerm2"
APP = 'application id "com.googlecode.iterm2"'
SEP = "\x1f"
# (terminal, window number, error) of windows the last scan could not read
PROBLEMS = []


def read_sessions():
    script = r'''
set sep to (character id 31)
set res to ""
tell %s
  set n to count of windows
  repeat with wi from 1 to n
    try
      set w to window wi
      set b to bounds of w
      set bt to "" & (item 1 of b) & "," & (item 2 of b) & "," & (item 3 of b) & "," & (item 4 of b)
      set ti to 0
      repeat with t in tabs of w
        set ti to ti + 1
        repeat with s in sessions of t
          set res to res & (id of w) & sep & bt & sep & ti & sep & (tty of s) & sep & (name of s) & sep & (profile name of s) & linefeed
        end repeat
      end repeat
    on error errMsg
      set res to res & "!" & sep & wi & sep & errMsg & linefeed
    end try
  end repeat
end tell
return res
''' % APP
    return parse_rows(procs.osa(script))


def parse_rows(text):
    """Output of read_sessions -> rows; a window that could not be read lands in PROBLEMS."""
    rows = []
    for line in text.splitlines():
        parts = line.split(SEP)
        if parts[0] == "!" and len(parts) >= 3:
            PROBLEMS.append((LABEL, parts[1], SEP.join(parts[2:])))
            continue
        if len(parts) < 6:
            continue
        wid, bounds, tab, tty, name, profile = parts[:6]
        rows.append({"window_id": int(wid), "bounds": [int(x) for x in bounds.split(",")], "tab": int(tab),
                     "tty": tty.strip(), "name": name, "profile": profile})
    return rows


def group_rows(rows):
    groups = {}
    for r in rows:
        groups.setdefault(r["window_id"], []).append(r)
    result = []
    for wid, members in groups.items():
        members.sort(key=lambda r: r["tab"])
        result.append({"terminal": NAME, "bounds": members[0]["bounds"], "profile": members[0]["profile"],
                       "first_id": wid,
                       "tabs": [{"tty": r["tty"], "title": "", "name": r["name"]} for r in members]})
    return result


def installed():
    out = procs.run(["/usr/bin/mdfind", "kMDItemCFBundleIdentifier == 'com.googlecode.iterm2'"])
    return bool(out.strip()) or os.path.isdir("/Applications/iTerm.app")


def list_windows():
    del PROBLEMS[:]
    if not procs.app_running(PROCESS):
        return []
    return group_rows(read_sessions())


# A freshly launched iTerm2 opens its own start window; commands sent before that has
# settled end up in the wrong place, so wait for it first.
HANDLERS = """
on itStart()
  if application id "com.googlecode.iterm2" is not running then
    tell application id "com.googlecode.iterm2" to launch
    delay 3
  end if
end itStart
"""


def _create(kind, profile):
    lines = []
    if profile:
        lines += ['try', '  set newItem to (create %s with profile %s)' % (kind, procs.as_str(profile)),
                  'on error', '  set newItem to (create %s with default profile)' % kind, 'end try']
    else:
        lines.append('set newItem to (create %s with default profile)' % kind)
    return lines


def restore_script(windows):
    """AppleScript lines that reopen the windows; counts in nTabs of the surrounding script."""
    out = []
    for w in windows:
        bounds = "{%d, %d, %d, %d}" % tuple(w["bounds"])
        out.append('itStart()')
        out.append('tell %s' % APP)
        out.append('  activate')
        for i, cmd in enumerate(w["commands"]):
            if i == 0:
                out += ['  ' + l for l in _create("window", w.get("profile"))]
                out += ['  set theWindow to window id (id of newItem)', '  delay 0.6', '  set bounds of theWindow to %s' % bounds,
                        '  tell current session of theWindow to write text %s' % procs.as_str(cmd)]
            else:
                out.append('  tell theWindow')
                out += ['    ' + l for l in _create("tab", w.get("profile"))]
                out.append('  end tell')
                out.append('  delay 0.6')
                out.append('  tell current session of newItem to write text %s' % procs.as_str(cmd))
            out += ['  set nTabs to nTabs + 1', '  delay 0.4']
        # The tab bar changes the window height, so set the bounds again at the end.
        out += ['  set bounds of theWindow to %s' % bounds, 'end tell']
    return out
