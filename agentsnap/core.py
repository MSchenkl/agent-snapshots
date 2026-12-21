"""Snapshots: scan open terminal windows, save, show, restore."""
import json
import os
import shlex
import shutil
import sys
from datetime import datetime

from . import agents, procs, terminals
from .i18n import T, count

FORMAT_VERSION = 2
REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Problem(Exception):
    """An error that is shown to the user as plain text."""


def data_dir():
    return os.environ.get("AGENT_SNAPSHOTS_DIR") or os.path.join(
        procs.HOME, "Library/Application Support/Agent Snapshots")


def snap_dir():
    return os.path.join(data_dir(), "snapshots")


def migrate_legacy():
    """Copy snapshots of the former version (folder 'snapshots' next to the program) once."""
    old = os.path.join(REPO_DIR, "snapshots")
    new = snap_dir()
    if not os.path.isdir(old) or os.path.abspath(old) == os.path.abspath(new):
        return
    os.makedirs(new, exist_ok=True)
    for fn in os.listdir(old):
        if fn.endswith(".json") and not os.path.exists(os.path.join(new, fn)):
            shutil.copy2(os.path.join(old, fn), os.path.join(new, fn))


def safe_name(name):
    name = name.strip()
    if not name or "/" in name or name.startswith("."):
        raise Problem(T("bad_name", repr(name)))
    return name


def snap_path(name):
    return os.path.join(snap_dir(), safe_name(name) + ".json")


# ---------------------------------------------------------------- scanning

def scan():
    """All open windows of all supported terminals."""
    windows = []
    for term in terminals.ALL:
        windows += term.list_windows()
    return windows


def describe_tab(tab):
    """What runs in a tab: an agent with its session, or a shell with its folder."""
    tty_procs = procs.tty_processes(tab["tty"])
    adapter, proc = agents.find(tty_procs)
    if adapter:
        info = adapter.resolve(proc, procs.proc_cwd(proc["pid"]), tab.get("title") or tab.get("name") or "")
        info["dir"] = info["dir"] or procs.HOME
        return dict(info, kind="agent", agent=adapter.NAME, tab_title=tab.get("title", ""))
    # foreground process (stat contains '+'), else the shell
    fg = [p for p in tty_procs if "+" in p["stat"] and not p["command"].startswith("login")]
    shell = [p for p in tty_procs if procs.is_shell(p["command"])]
    target = (fg or shell or tty_procs or [None])[-1]
    cwd = procs.proc_cwd(target["pid"]) if target else None
    return {"kind": "shell", "dir": cwd or procs.HOME, "title": tab.get("title", ""),
            "command": target["command"] if target and target not in shell else None}


def selected(spec, windows=None):
    windows = scan() if windows is None else windows
    out = []
    for n in spec.split(","):
        n = n.strip()
        if not n:
            continue
        i = int(n)
        if i < 1 or i > len(windows):
            raise Problem(T("no_window", i))
        out.append(windows[i - 1])
    return out


def saved_tab(d):
    """The part of describe_tab's result that goes into a snapshot."""
    if d["kind"] != "agent":
        return d
    return {"kind": "agent", "agent": d["agent"], "dir": d["dir"], "session_id": d["session_id"],
            "session_title": d["title"], "matched_by": d["matched_by"], "guessed": bool(d["guessed"]),
            "title": d["tab_title"]}


def build_windows(spec, windows=None):
    windows = scan() if windows is None else windows
    chosen = selected(spec, windows)
    described = [[describe_tab(t) for t in w["tabs"]] for w in chosen]
    # Agents that can only be told apart by looking at all their tabs at once (opencode)
    # also see their tabs in windows that are not saved, so no session is given out twice.
    for adapter in agents.ALL:
        if not hasattr(adapter, "reconcile"):
            continue
        mine = [d for tabs in described for d in tabs if d.get("agent") == adapter.NAME]
        if not mine:
            continue
        for w in windows:
            if any(w is c for c in chosen):
                continue
            for t in w["tabs"]:
                if agents.find(procs.tty_processes(t["tty"]))[0] is adapter:
                    mine.append(describe_tab(t))
        adapter.reconcile(mine)
    return [{"terminal": w["terminal"], "bounds": w["bounds"], "profile": w["profile"],
             "tabs": [saved_tab(d) for d in tabs]} for w, tabs in zip(chosen, described)]


def agent_count(window):
    """Number of tabs of a scanned window in which an agent runs."""
    return sum(1 for t in window["tabs"] if agents.find(procs.tty_processes(t["tty"]))[0])


def preselect(windows):
    """Numbers (1-based) of the windows to tick in the window list: every window with an
    agent, else the first one. Ticking only the first one dropped agents in other windows
    without a word (issue #1)."""
    hits = [i for i, w in enumerate(windows, 1) if agent_count(w)]
    return hits or ([1] if windows else [])


def scan_problems():
    """Windows the last scan() could not read: [(terminal label, window, error)]."""
    return [p for term in terminals.ALL for p in getattr(term, "PROBLEMS", [])]


def selection_notes(spec, windows):
    """Lines that warn about what a snapshot of these windows would leave out."""
    chosen = {int(n) for n in spec.split(",") if n.strip()}
    notes = []
    for i, w in enumerate(windows, 1):
        n = agent_count(w) if i not in chosen else 0
        if n:
            notes.append(T("left_out", i, terminal_label(w["terminal"]), count(n, "agent")))
    for label, wid, err in scan_problems():
        notes.append(T("unreadable", label, wid, err))
    return notes


def with_notes(text, notes):
    return text + ("\n\n" + T("notes") + "\n" + "\n".join("- " + n for n in notes) if notes else "")


# ---------------------------------------------------------------- snapshot files

def upgrade(data):
    """Read snapshots of format 1 (opencode only, Apple Terminal only)."""
    if data.get("version", 1) >= FORMAT_VERSION:
        return data
    for w in data.get("windows", []):
        w.setdefault("terminal", "apple_terminal")
        for t in w.get("tabs", []):
            if t.get("kind") == "opencode":
                t["kind"], t["agent"] = "agent", "opencode"
            t.setdefault("guessed", False)
    data["version"] = FORMAT_VERSION
    return data


def load(name):
    path = snap_path(name)
    if not os.path.exists(path):
        raise Problem(T("not_found", name))
    with open(path, encoding="utf-8") as f:
        return upgrade(json.load(f))


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------- text output

def tab_label(tab):
    if tab["kind"] == "agent":
        label = agents.BY_NAME[tab["agent"]].LABEL if tab["agent"] in agents.BY_NAME else tab["agent"]
        if tab.get("session_id"):
            mark = " [%s]" % T("guessed") if tab.get("guessed") else ""
            return "%s: %s (%s)%s" % (label, tab.get("session_title") or "?", tab["session_id"][:16], mark)
        adapter = agents.BY_NAME.get(tab["agent"])
        key = "unmatched_shell" if adapter and adapter.resume_command(None) is None else "unmatched"
        return "%s: %s %s" % (label, T(key), procs.short_path(tab["dir"]))
    extra = " [%s: %s]" % (T("was_running"), tab["command"][:40]) if tab.get("command") else ""
    return "%s: %s%s" % (T("shell"), procs.short_path(tab["dir"]), extra)


def terminal_label(name):
    return terminals.BY_NAME[name].LABEL if name in terminals.BY_NAME else name


def format_windows(wins):
    lines = []
    for wi, w in enumerate(wins, 1):
        lines.append("%s %d (%s, %s):" % (T("window"), wi, terminal_label(w.get("terminal")),
                                          count(len(w["tabs"]), "tab")))
        for ti, t in enumerate(w["tabs"], 1):
            lines.append("  %d. %s" % (ti, tab_label(t)))
    return "\n".join(lines)


def stamp(text):
    return (text or "")[:16].replace("T", " ")


# ---------------------------------------------------------------- restore

def tab_command(tab):
    d = tab.get("dir") or procs.HOME
    if not os.path.isdir(d):
        d = procs.HOME
    cmd = "cd %s" % shlex.quote(d)
    if tab["kind"] == "agent" and tab.get("agent") in agents.BY_NAME:
        resume = agents.BY_NAME[tab["agent"]].resume_command(tab.get("session_id"))
        if resume:
            cmd += " && " + resume
    return cmd


def saved_terminals(data):
    """Names of the terminals the windows of a snapshot were saved in, in order."""
    names = []
    for w in data["windows"]:
        name = w.get("terminal") if w.get("terminal") in terminals.BY_NAME else terminals.apple_terminal.NAME
        if w["tabs"] and name not in names:
            names.append(name)
    return names


def terminal_choices(data):
    """Choices for restoring: [(key, label, is default)]. Only installed terminals.

    The terminal the snapshot was saved in is the default. A snapshot with windows from
    several terminals gets the extra default 'saved', which keeps every window where it was.
    """
    saved = saved_terminals(data)
    installed = [t for t in terminals.ALL if t.installed()]
    mixed = len(saved) > 1
    default = saved[0] if saved and not mixed and terminals.BY_NAME[saved[0]] in installed else None
    choices = [("saved", T("as_saved_mixed"), True)] if mixed else []
    for t in installed:
        label = "%s (%s)" % (t.LONG_LABEL, T("as_saved")) if t.NAME == default else t.LONG_LABEL
        choices.append((t.NAME, label, t.NAME == default))
    if choices and not any(c[2] for c in choices):
        choices[0] = (choices[0][0], choices[0][1], True)
    return choices


def restore_script(data, terminal=None):
    """One AppleScript for the whole snapshot. Returns '<tabs>TAB<fallbacks>TAB<last error>'.

    `terminal` (a key of terminals.BY_NAME) opens every window in that terminal instead of
    the one it was saved in. A saved profile only fits its own terminal and is dropped then.

    The script always runs in its own osascript process and uses no scripting addition
    commands (no "do shell script", "display dialog", "ASCII character", "run script" ...):
    on recent macOS, Terminal rejects "do script" and "count" with error -1708 once such a
    command ran in the same process.
    """
    if terminal in (None, "", "saved"):
        forced = None
    elif terminal in terminals.BY_NAME:
        forced = terminals.BY_NAME[terminal]
    else:
        raise Problem(T("bad_terminal", terminal))
    body, used = [], []
    for w in data["windows"]:
        if not w["tabs"]:
            continue
        own = terminals.BY_NAME.get(w.get("terminal"), terminals.apple_terminal)
        term = forced or own
        if not term.installed():
            term = terminals.apple_terminal
        if term not in used:
            used.append(term)
        body += term.restore_script([{"bounds": w["bounds"], "profile": w.get("profile") if term is own else None,
                                      "commands": [tab_command(t) for t in w["tabs"]]}])
    lines = ['set nTabs to 0', 'set nFallback to 0', 'set lastErr to ""'] + body
    # "character id 9", not "tab": with iTerm2's dictionary loaded, "tab" can mean its tab class.
    lines.append('set sepChar to (character id 9)')
    lines.append('return (nTabs as text) & sepChar & (nFallback as text) & sepChar & lastErr')
    return "\n".join(lines) + "\n" + "".join(t.HANDLERS for t in used)


def restore_report(name, result):
    parts = (result.split("\t") + ["0", ""])[:3]
    try:
        n_tabs, n_fallback = int(parts[0]), int(parts[1])
    except ValueError:
        n_tabs, n_fallback = 0, 0
    msg = T("restored", name, n_tabs, T("tab_1" if n_tabs == 1 else "tab_n"))
    if n_fallback:
        msg += "\n\n" + T("fallback", n_fallback)
        if parts[2]:
            msg += "\n\n" + T("error", parts[2])
    return msg


def open_sessions():
    """(agent, session id) of every agent tab that is open right now."""
    found = set()
    for w in scan():
        for t in w["tabs"]:
            d = describe_tab(t)
            if d["kind"] == "agent" and d.get("session_id"):
                found.add((d["agent"], d["session_id"]))
    return found


# ---------------------------------------------------------------- commands

def cmd_groups():
    windows = scan()
    ticked = preselect(windows)
    for i, w in enumerate(windows, 1):
        titles = " | ".join((t["name"] or "")[:35] for t in w["tabs"])
        print("%d\t%s %d (%s): %s – %s\t%d" % (i, T("window"), i, terminal_label(w["terminal"]),
                                               count(len(w["tabs"]), "tab"), titles, 1 if i in ticked else 0))


def cmd_preview(spec):
    windows = scan()
    print(with_notes(format_windows(build_windows(spec, windows)), selection_notes(spec, windows)))


def cmd_save(name, spec):
    path = snap_path(name)
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    created = now
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            created = json.load(f).get("created", now)
    windows = scan()
    data = {"version": FORMAT_VERSION, "name": name.strip(), "created": created, "updated": now,
            "windows": build_windows(spec, windows)}
    write(path, data)
    print(with_notes("%s: %s\n\n%s" % (T("saved"), name, format_windows(data["windows"])),
                     selection_notes(spec, windows)))


def cmd_list():
    if not os.path.isdir(snap_dir()):
        return
    items = []
    for fn in os.listdir(snap_dir()):
        if not fn.endswith(".json"):
            continue
        try:
            with open(os.path.join(snap_dir(), fn), encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        wins = d.get("windows", [])
        saved = saved_terminals(upgrade(d))
        items.append((fn[:-5], "%s, %s, %s %s" % (count(len(wins), "window"),
                                                   count(sum(len(w["tabs"]) for w in wins), "tab"),
                                                   T("as_of"), stamp(d.get("updated"))),
                      saved[0] if len(saved) == 1 else "saved"))
    # third column: terminal the snapshot was saved in, "saved" if it has windows of several
    for name, desc, term in sorted(items, key=lambda x: x[0].lower()):
        print("%s\t%s\t%s" % (name, desc, term))


def cmd_show(name):
    d = load(name)
    print(T("snapshot_head", d["name"], stamp(d.get("created")), stamp(d.get("updated"))) + "\n")
    print(format_windows(d["windows"]))


def cmd_conflicts(name):
    d = load(name)
    running = open_sessions()
    for w in d["windows"]:
        for t in w["tabs"]:
            if t["kind"] == "agent" and (t.get("agent"), t.get("session_id")) in running:
                print("%s (%s)" % (t.get("session_title") or "?", t["session_id"]))


def cmd_terminals(name=None):
    """Without a name: the installed terminals. With one: the choices for that snapshot."""
    if name is None:
        for t in terminals.ALL:
            if t.installed():
                print("%s\t%s" % (t.NAME, t.LONG_LABEL))
        return
    for key, label, default in terminal_choices(load(name)):
        print("%s\t%s\t%d" % (key, label, 1 if default else 0))


def cmd_plan(name, terminal=None):
    print(restore_script(load(name), terminal))


def cmd_restore(name, terminal=None):
    d = load(name)
    print(restore_report(d["name"], procs.osa(restore_script(d, terminal))))


def cmd_rename(old, new):
    src, dst = snap_path(old), snap_path(new)
    if not os.path.exists(src):
        raise Problem(T("not_found", old))
    if os.path.exists(dst):
        raise Problem(T("exists", new))
    with open(src, encoding="utf-8") as f:
        d = json.load(f)
    d["name"] = new.strip()
    write(dst, d)
    os.remove(src)
    print(T("renamed", old, new))


def cmd_delete(name):
    path = snap_path(name)
    if not os.path.exists(path):
        raise Problem(T("not_found", name))
    os.remove(path)
    print(T("deleted", name))


# command -> (function, least and most number of arguments)
COMMANDS = {
    "groups": (cmd_groups, 0, 0), "preview": (cmd_preview, 1, 1), "save": (cmd_save, 2, 2),
    "list": (cmd_list, 0, 0), "show": (cmd_show, 1, 1), "conflicts": (cmd_conflicts, 1, 1),
    "terminals": (cmd_terminals, 0, 1), "plan": (cmd_plan, 1, 2), "restore": (cmd_restore, 1, 2),
    "rename": (cmd_rename, 2, 2), "delete": (cmd_delete, 1, 1),
}


def main(argv):
    from . import i18n
    argv = list(argv)
    lang = None
    if "--lang" in argv:
        i = argv.index("--lang")
        lang = argv[i + 1] if i + 1 < len(argv) else None
        del argv[i:i + 2]
    i18n.set_language(lang)
    if not argv or argv[0] not in COMMANDS or not COMMANDS[argv[0]][1] <= len(argv) - 1 <= COMMANDS[argv[0]][2]:
        print(T("usage"), file=sys.stderr)
        return 1
    try:
        migrate_legacy()
        COMMANDS[argv[0]][0](*argv[1:])
    except Problem as e:
        print(str(e), file=sys.stderr)
        return 1
    except (RuntimeError, OSError, ValueError) as e:
        print(T("error", e), file=sys.stderr)
        return 1
    return 0
