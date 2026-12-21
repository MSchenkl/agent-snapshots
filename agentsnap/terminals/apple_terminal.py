"""Apple Terminal.

With merged tabs every tab is its own AppleScript window; tabs with the same
position and size are treated as one window. The exact tab order needs the
Accessibility permission, otherwise the order of opening is used.
New tabs can only be opened with Cmd+T (System Events), which also needs it.
"""
import os
import re

from .. import procs

NAME = "apple_terminal"
LABEL = "Terminal"
LONG_LABEL = "Apple Terminal"
PROCESS = "Terminal"
SEP = "\x1f"
# (terminal, window id, error) of windows the last scan could not read
PROBLEMS = []


def read_windows():
    # Note: no "ASCII character" here. On recent macOS that scripting addition breaks
    # the following "count windows" (error -1708); "character id" is safe.
    script = r'''
set sep to (character id 31)
set res to ""
tell application "Terminal"
  set ids to id of every window whose visible is true
  repeat with wid in ids
    try
      set w to window id wid
      set t to selected tab of w
      set b to bounds of w
      set ct to ""
      try
        set ct to custom title of t
      end try
      set pn to ""
      try
        set pn to name of current settings of t
      end try
      set res to res & wid & sep & (item 1 of b) & "," & (item 2 of b) & "," & (item 3 of b) & "," & (item 4 of b) & sep & (tty of t) & sep & ct & sep & pn & sep & (name of w) & linefeed
    on error errMsg
      set res to res & "!" & sep & wid & sep & errMsg & linefeed
    end try
  end repeat
end tell
return res
'''
    return parse_rows(procs.osa(script))


def parse_rows(text):
    """Output of read_windows -> rows; a window that could not be read lands in PROBLEMS."""
    rows = []
    for line in text.splitlines():
        parts = line.split(SEP)
        if parts[0] == "!" and len(parts) >= 3:
            PROBLEMS.append((LABEL, parts[1], SEP.join(parts[2:])))
            continue
        if len(parts) < 6:
            continue
        wid, bounds, tty, ctitle, profile, wname = parts[:6]
        rows.append({"window_id": int(wid), "bounds": [int(x) for x in bounds.split(",")], "tty": tty.strip(),
                     "title": ctitle, "profile": profile, "window_name": wname})
    return rows


def tab_order_via_accessibility():
    """Tab titles per window in visible order, or None without the permission."""
    script = r'''
set res to ""
tell application "System Events" to tell process "Terminal"
  repeat with w in windows
    try
      set names to name of every radio button of tab group 1 of w
      set AppleScript's text item delimiters to (character id 31)
      set res to res & (names as text) & linefeed
    end try
  end repeat
end tell
return res
'''
    try:
        out = procs.osa(script)
    except RuntimeError:
        return None
    return [l.split(SEP) for l in out.splitlines() if l]


def _norm(name):
    """Make a window name and an Accessibility tab title comparable.

    Terminal shows the same tab as "folder — title — process — 126×68" in the window name
    and as "/full/path/folder — title — process" in the tab bar.
    """
    parts = name.split(" — ")
    if len(parts) > 1 and re.match(r"^\d+×\d+$", parts[-1].strip()):
        parts = parts[:-1]
    first = parts[0].strip()
    if first.startswith(("/", "~")) and first.rstrip("/") not in ("", "~"):
        parts[0] = os.path.basename(first.rstrip("/"))
    return " — ".join(p.strip() for p in parts)


def _same_tab(window_name, ax_title):
    if window_name.startswith(ax_title) or ax_title.startswith(window_name.split(" — ")[0]):
        return True
    a, b = _norm(window_name), _norm(ax_title)
    return bool(a and b) and (a == b or a.startswith(b) or b.startswith(a))


def order_members(members, order):
    """Sort the tabs of one window by the visible order read through Accessibility."""
    if not order:
        return members
    for titles in order:
        if len(titles) != len(members):
            continue
        hits, left = [], list(members)
        for t in titles:
            # exact matches first, so similar names do not steal each other's place
            m = next((r for r in left if _norm(r["window_name"]) == _norm(t)), None) \
                or next((r for r in left if _same_tab(r["window_name"], t)), None)
            if m is None:
                break
            hits.append(m)
            left.remove(m)
        if len(hits) == len(members):
            return hits
    return members


def group_rows(rows, order=None):
    """Group tabs into windows (same bounds = same window)."""
    groups = {}
    for r in rows:
        groups.setdefault(tuple(r["bounds"]), []).append(r)
    result = []
    for bounds, members in groups.items():
        members.sort(key=lambda r: r["window_id"])  # fallback: order of opening
        members = order_members(members, order)
        result.append({"terminal": NAME, "bounds": list(bounds), "profile": members[0]["profile"],
                       "first_id": min(r["window_id"] for r in members),
                       "tabs": [{"tty": r["tty"], "title": r["title"],
                                 "name": r["title"] or r["window_name"].split(" — ")[0]} for r in members]})
    result.sort(key=lambda g: g["first_id"])
    return result


def installed():
    return True


def list_windows():
    del PROBLEMS[:]
    if not procs.app_running(PROCESS):
        return []
    rows = read_windows()
    return group_rows(rows, tab_order_via_accessibility() if rows else None)


# AppleScript handlers used by restore_script. "front window" is not reliable right after
# "do script" (the new window may not be in front yet), so a new window or tab is always
# looked up by its tty.
HANDLERS = r"""
on atTtys()
  set found to {}
  tell application "Terminal"
    set ids to id of every window whose visible is true
    repeat with wid in ids
      try
        set end of found to (tty of selected tab of window id wid)
      end try
    end repeat
  end tell
  return found
end atTtys

on atWindowForTty(theTty)
  tell application "Terminal"
    set ids to id of every window whose visible is true
    repeat with wid in ids
      try
        if (tty of selected tab of window id wid) is theTty then return (wid as integer)
      end try
    end repeat
  end tell
  return 0
end atWindowForTty

on atNewWindow(cmd, b, prof)
  tell application "Terminal"
    activate
    set newTab to do script cmd
    set theTty to tty of newTab
  end tell
  set wid to 0
  repeat 10 times
    set wid to atWindowForTty(theTty)
    if wid is not 0 then exit repeat
    delay 0.2
  end repeat
  if wid is not 0 then
    tell application "Terminal"
      set bounds of window id wid to b
      try
        if prof is not "" then set current settings of selected tab of window id wid to settings set prof
      end try
      set frontmost of window id wid to true
    end tell
  end if
  return wid
end atNewWindow

on atSetBounds(wid, b)
  -- A new window can still be settling when its bounds are first set, so set them again.
  if wid is 0 then return
  try
    tell application "Terminal" to set bounds of window id wid to b
  end try
end atSetBounds

on atNewTab(cmd, wid)
  set oldTtys to atTtys()
  tell application "Terminal"
    set frontmost of window id wid to true
    activate
  end tell
  delay 0.3
  tell application "System Events" to tell process "Terminal" to keystroke "t" using command down
  set newWid to 0
  repeat 15 times
    delay 0.2
    repeat with t in atTtys()
      if oldTtys does not contain (t as text) then set newWid to atWindowForTty(t as text)
    end repeat
    if newWid is not 0 then exit repeat
  end repeat
  if newWid is 0 then error "no new tab appeared"
  tell application "Terminal" to do script cmd in selected tab of window id newWid
  return newWid
end atNewTab
"""


def restore_script(windows):
    """AppleScript lines that reopen the windows; counts in nTabs, nFallback, lastErr."""
    out = []
    for w in windows:
        bounds = "{%d, %d, %d, %d}" % tuple(w["bounds"])
        profile = procs.as_str(w.get("profile") or "")
        for i, cmd in enumerate(w["commands"]):
            c = procs.as_str(cmd)
            if i == 0:
                out += ['set curWid to atNewWindow(%s, %s, %s)' % (c, bounds, profile), 'delay 0.5']
            else:
                out += ['try',
                        '  if curWid is 0 then error "no window"',
                        '  set curWid to atNewTab(%s, curWid)' % c,
                        'on error errMsg number errNum',
                        '  set lastErr to errMsg & " (" & errNum & ")"',
                        '  set nFallback to nFallback + 1',
                        '  set curWid to atNewWindow(%s, %s, %s)' % (c, bounds, profile),
                        'end try',
                        'delay 0.5']
            out.append('set nTabs to nTabs + 1')
        out.append('atSetBounds(curWid, %s)' % bounds)
    return out
