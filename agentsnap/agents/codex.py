"""Codex CLI: map a running `codex` process to its session (thread).

The terminal client keeps its rollout file open:
<home>/sessions/YYYY/MM/DD/rollout-<time>-<thread id>.jsonl (checked with codex-cli 0.154).
Fallbacks: `codex resume <id>` on the command line, then the newest terminal thread
for the same directory that was written after the process started, taken from
<home>/state_*.sqlite (a guess, read only). A Codex without any message has no thread.
"""
import glob
import os
import re
import shlex
import sqlite3

from .. import procs

NAME = "codex"
LABEL = "Codex"
BINARIES = ("codex",)
UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
RX_ROLLOUT = re.compile(r"/rollout-[^/]*?(" + UUID + r")\.jsonl$")


def home_dir():
    return os.environ.get("CODEX_HOME") or os.path.join(procs.HOME, ".codex")


def session_from_files(paths):
    for p in paths:
        m = RX_ROLLOUT.search(p)
        if m:
            return m.group(1)
    return None


def session_from_args(cmd):
    m = re.search(r"\bresume\s+(?:-\S+\s+)*(" + UUID + r")", cmd)
    return m.group(1) if m else None


def state_db():
    def version(path):
        m = re.search(r"state_(\d+)\.sqlite$", path)
        return int(m.group(1)) if m else -1
    files = glob.glob(os.path.join(home_dir(), "state_*.sqlite"))
    return max(files, key=version) if files else None


def db_query(sql, args=(), path=None):
    path = path or state_db()
    if not path or not os.path.exists(path):
        return []
    try:
        con = sqlite3.connect("file:%s?mode=ro" % path, uri=True, timeout=5)
    except sqlite3.Error:
        return []
    try:
        return con.execute(sql, args).fetchall()
    except sqlite3.Error:
        return []  # schema of another Codex version
    finally:
        con.close()


def newest_thread(cwd, since_ms=0, path=None):
    """Newest terminal thread for a directory that was written since `since_ms`.

    Desktop-app threads are left out. The time limit keeps a fresh Codex without any
    message from being mistaken for an older thread in the same folder.
    """
    if not cwd:
        return None
    rows = db_query("select id from threads where cwd = ? and source = 'cli' and archived = 0 "
                    "and updated_at_ms >= ? order by updated_at_ms desc limit 1", (cwd, int(since_ms)), path)
    return rows[0][0] if rows else None


def session_title(session_id, path=None):
    rows = db_query("select name, title from threads where id = ?", (session_id,), path)
    if not rows:
        return None
    text = (rows[0][0] or rows[0][1] or "").strip()
    return text.splitlines()[0][:60] if text else None


def resolve(proc, cwd, tab_title=""):
    sid, how, guessed = session_from_files(procs.proc_open_files(proc["pid"])), "open-rollout", False
    if not sid:
        sid, how = session_from_args(proc["command"]), "args"
    if not sid:
        started = procs.proc_lstart(proc["pid"])
        since_ms = started.timestamp() * 1000 if started else 0
        sid, how, guessed = newest_thread(cwd, since_ms), "newest-thread", True
    if not sid:
        return {"session_id": None, "matched_by": None, "guessed": False, "dir": cwd, "title": None}
    return {"session_id": sid, "matched_by": how, "guessed": guessed, "dir": cwd, "title": session_title(sid)}


def resume_command(session_id):
    if session_id:
        return "codex resume %s" % shlex.quote(session_id)
    return "codex"
