"""opencode: map a running `opencode` process to its session.

opencode has no file that links a process to its session, and the layout changed
between versions, so several ways are tried in this order:
1. older versions: start time of the process against "creating instance" lines in
   opencode.log (run id -> last session.id)
2. the -s / --session argument of the process
3. the tab title "OC | <title>" against opencode.db
4. the session of the same folder that was used since the process started (a guess;
   the only way with opencode 2.x, checked with 2.4.1)
1 to 3 only tell the session a process started with. A session switched to inside a running
opencode is not in them, so reconcile() checks all opencode tabs of a scan together against
the database (issue #1): a tab whose folder has a session that was viewed or changed after
its start session, and that no other tab holds, gets that session. Databases without
time_viewed (opencode 1.x) have only time_updated: there a tab keeps its start session unless
that session was changed since the process started (issue found 2026-12-21: an idle tab got the
session of a closed tab).
opencode.db is opened read only. The table is `session_v2` in 2.x, `session` before.
"""
import os
import re
import shlex
import sqlite3
from datetime import datetime, timezone

from .. import procs

NAME = "opencode"
LABEL = "opencode"
BINARIES = ("opencode",)
START_TOLERANCE = 15  # seconds between process start and "creating instance"

_LOG_CACHE = None


def data_dir():
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(procs.HOME, ".local/share")
    return os.path.join(base, "opencode")


def log_path():
    return os.path.join(data_dir(), "log/opencode.log")


def db_path():
    return os.path.join(data_dir(), "opencode.db")


def parse_log(path=None):
    """run id -> {created: [(time, directory)], last_session: ses_...}"""
    global _LOG_CACHE
    if path is None and _LOG_CACHE is not None:
        return _LOG_CACHE
    runs = {}
    src = path or log_path()
    if os.path.exists(src):
        rx_ts = re.compile(r"^timestamp=(\S+) .*?run=([0-9a-f]+)")
        rx_ses = re.compile(r"session\.id=(ses_[A-Za-z0-9]{10,})")
        with open(src, encoding="utf-8", errors="replace") as f:
            for line in f:
                m = rx_ts.match(line)
                if not m:
                    continue
                ts, rid = m.group(1), m.group(2)
                r = runs.setdefault(rid, {"created": [], "last_session": None})
                if 'message="creating instance"' in line:
                    d = re.search(r"directory=(.*)$", line)
                    try:
                        t = datetime.strptime(ts.rstrip("Z")[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
                        r["created"].append((t, d.group(1).strip() if d else None))
                    except ValueError:
                        pass
                s = rx_ses.search(line)
                if s:
                    r["last_session"] = s.group(1)
    if path is None:
        _LOG_CACHE = runs
    return runs


def db_query(sql, args=()):
    if not os.path.exists(db_path()):
        return []
    try:
        con = sqlite3.connect("file:%s?mode=ro" % db_path(), uri=True, timeout=5)
    except sqlite3.Error:
        return []
    try:
        return con.execute(sql, args).fetchall()
    except sqlite3.Error:
        return []
    finally:
        con.close()


_TABLE = None


def session_table():
    """(table name, set of its columns); opencode 2.x renamed `session` to `session_v2`."""
    global _TABLE
    if _TABLE is None:
        _TABLE = ("session", set())
        for name in ("session_v2", "session"):
            cols = {r[0] for r in db_query("select name from pragma_table_info('%s')" % name)}
            if cols:
                _TABLE = (name, cols)
                break
    return _TABLE


def session_info(sid):
    table, cols = session_table()
    name = "coalesce(nullif(title, ''), slug)" if "slug" in cols else "title"
    rows = db_query("select %s, directory from %s where id = ?" % (name, table), (sid,))
    return rows[0] if rows else (None, None)


def session_since(cwd, start_ms):
    """Session of a folder that was created, changed or viewed since `start_ms`."""
    table, cols = session_table()
    if not cwd or "directory" not in cols:
        return None
    used = used_expr(cols)
    top = "and parent_id is null " if "parent_id" in cols else ""
    if "time_archived" in cols:
        top += "and time_archived is null "
    rows = db_query("select id from %s where directory = ? %sand %s >= ? order by %s desc limit 1"
                    % (table, top, used, used), (cwd, int(start_ms)))
    return rows[0][0] if rows else None


def used_expr(cols):
    return "max(coalesce(time_updated, 0), coalesce(time_viewed, 0))" if "time_viewed" in cols \
        else "coalesce(time_updated, 0)"


def folder_sessions(cwd):
    """[(id, last use in ms)] of the top-level, not archived sessions of a folder, newest first."""
    table, cols = session_table()
    if not cwd or "directory" not in cols:
        return []
    where = "directory = ?"
    if "parent_id" in cols:
        where += " and parent_id is null"
    if "time_archived" in cols:
        where += " and time_archived is null"
    used = used_expr(cols)
    return db_query("select id, %s from %s where %s order by %s desc" % (used, table, where, used), (cwd,))


def reconcile(tabs):
    """Fix the sessions of all opencode tabs of one scan in place (dicts as made by resolve,
    with _start_ms). Each session goes to one tab at most."""
    by_dir = {}
    for t in tabs:
        by_dir.setdefault(t.get("dir"), []).append(t)
    for cwd, group in by_dir.items():
        sessions = folder_sessions(cwd)
        if not sessions:
            continue
        used = dict(sessions)
        has_viewed = "time_viewed" in session_table()[1]
        hints = [t.get("session_id") for t in group]
        taken = set()
        for t, hint in zip(group, hints):
            if hint in taken:
                hint = None  # a second tab with the same start session
            others = set(h for h in hints if h and h != hint) | taken
            if hint and not has_viewed and used.get(hint, 0) <= t["_start_ms"]:
                # Without time_viewed (opencode 1.x) only a change counts as use. A start session that
                # was not changed since the process started gives no sign of a switch, and other sessions
                # of the folder (closed tabs, `opencode run`) must not be handed to this tab.
                taken.add(hint)
                continue
            since = max(t["_start_ms"], used.get(hint, 0)) if hint else t["_start_ms"] - 2000
            newer = [sid for sid, u in sessions if sid not in others and sid != hint and u > since]
            if newer:
                t["session_id"], t["guessed"] = newer[0], True
                t["matched_by"] = "switched" if hint else "used-since-start"
                t["title"] = session_info(newer[0])[0]
            elif not hint and t.get("session_id"):
                t["session_id"] = t["matched_by"] = t["title"] = None  # its only guess belongs to another tab
                t["guessed"] = False
            taken.add(t.get("session_id"))


def session_from_log(start, cwd, runs=None):
    """Last session of the run that was created closest to the process start. If that run has no
    session in the log (a tab that was idle), the answer is None: a run created a few seconds
    earlier or later belongs to another process (tabs restored together start within seconds)."""
    best = None
    for r in (runs if runs is not None else parse_log()).values():
        for t, d in r["created"]:
            diff = abs((t - start).total_seconds())
            if diff <= START_TOLERANCE and (cwd is None or d is None or d == cwd):
                if best is None or diff < best[0]:
                    best = (diff, r["last_session"])
    return best[1] if best else None


def session_from_args(cmd):
    m = re.search(r"(?:-s|--session)[ =](ses_[A-Za-z0-9]+)", cmd)
    return m.group(1) if m else None


def session_from_title(title, cwd):
    m = re.match(r"^\s*OC\s*\|\s*(.+?)\s*$", title or "")
    if not m:
        return None
    t = m.group(1).rstrip(".").rstrip("…").strip()
    if not t:
        return None
    rows = db_query("select id, directory from %s where parent_id is null and title like ? "
                    "order by time_updated desc" % session_table()[0], (t + "%",))
    if cwd:
        rows = [r for r in rows if r[1] == cwd] or rows
    return rows[0][0] if rows else None


def resolve(proc, cwd, tab_title=""):
    start = procs.etime_to_start(proc["etime"])
    sid, how, guessed = session_from_log(start, cwd), "log", False
    if not sid:
        sid, how = session_from_args(proc["command"]), "args"
    if not sid:
        sid, how = session_from_title(tab_title, cwd), "title"
    if not sid:
        sid, how, guessed = session_since(cwd, start.timestamp() * 1000 - 2000), "used-since-start", True
    title, sdir = session_info(sid) if sid else (None, None)
    return {"session_id": sid, "matched_by": how if sid else None, "guessed": guessed if sid else False,
            "dir": cwd or sdir, "title": title, "_start_ms": start.timestamp() * 1000}


def resume_command(session_id):
    """None without a session: a bare `opencode` would create a new, empty session at once,
    which the next snapshot then saves in place of the real one (issue #1)."""
    if session_id:
        return "opencode -s %s" % shlex.quote(session_id)
    return None
