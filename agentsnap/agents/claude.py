"""Claude Code: map a running `claude` process to its session.

Claude Code keeps one file per live process in <config>/sessions/<pid>.json
(sessionId, cwd, procStart). Transcripts live in
<config>/projects/<encoded cwd>/<sessionId>.jsonl. Both are internal formats.
"""
import glob
import json
import os
import re
import shlex
from datetime import timedelta

from .. import procs

NAME = "claude"
LABEL = "Claude Code"
BINARIES = ("claude",)
START_TOLERANCE = 5  # seconds between ps start time and procStart in the session file


def config_dir():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(procs.HOME, ".claude")


def encode_dir(path):
    return re.sub(r"[^A-Za-z0-9]", "-", path)


def transcript_path(session_id):
    hits = glob.glob(os.path.join(config_dir(), "projects", "*", session_id + ".jsonl"))
    return hits[0] if hits else None


def _same_start(file_start, lstart):
    """procStart is written in UTC by current versions; accept local time as well."""
    if file_start is None or lstart is None:
        return True
    utc_offset = lstart.astimezone().utcoffset() or timedelta(0)
    for candidate in (file_start, file_start + utc_offset):
        if abs((candidate - lstart).total_seconds()) <= START_TOLERANCE:
            return True
    return False


def session_file(pid, lstart):
    path = os.path.join(config_dir(), "sessions", "%d.json" % pid)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    if not data.get("sessionId"):
        return None
    if not _same_start(procs.parse_ps_date(data.get("procStart")), lstart):
        return None  # stale file of an earlier process with the same pid
    return data


def session_from_args(cmd):
    m = re.search(r"(?:--resume|--session-id|-r)[ =]([0-9a-f]{8}-[0-9a-f-]{27})", cmd)
    return m.group(1) if m else None


def newest_transcript(cwd):
    if not cwd:
        return None
    files = glob.glob(os.path.join(config_dir(), "projects", encode_dir(cwd), "*.jsonl"))
    if not files:
        return None
    return os.path.basename(max(files, key=os.path.getmtime))[:-6]


def session_title(session_id):
    """Last title Claude Code stored in the transcript, else the first user message."""
    path = transcript_path(session_id)
    if not path:
        return None
    title, first = None, None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if '"custom-title"' in line or '"ai-title"' in line or '"agent-name"' in line:
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    title = d.get("customTitle") or d.get("aiTitle") or d.get("agentName") or title
                elif first is None and '"type":"user"' in line:
                    try:
                        content = json.loads(line).get("message", {}).get("content")
                    except ValueError:
                        continue
                    if isinstance(content, str) and not content.startswith("<"):
                        first = content.strip().splitlines()[0][:60] if content.strip() else None
    except OSError:
        return None
    return title or first


def resolve(proc, cwd, tab_title=""):
    """-> dict(session_id, matched_by, guessed, dir, title) for a running claude process."""
    data = session_file(proc["pid"], procs.proc_lstart(proc["pid"]))
    sid, how, guessed, title = None, None, False, None
    if data:
        sid, how = data["sessionId"], "session-file"
        cwd = data.get("cwd") or cwd
        title = data.get("name")
    if not sid:
        sid, how = session_from_args(proc["command"]), "args"
    if not sid:
        sid, how, guessed = newest_transcript(cwd), "newest-transcript", True
    if not sid:
        return {"session_id": None, "matched_by": None, "guessed": False, "dir": cwd, "title": None}
    return {"session_id": sid, "matched_by": how, "guessed": guessed, "dir": cwd,
            "title": session_title(sid) or title}


def resume_command(session_id):
    # A session without a transcript (no message sent yet) cannot be resumed.
    if session_id and transcript_path(session_id):
        return "claude --resume %s" % shlex.quote(session_id)
    return "claude"
