"""Process and AppleScript helpers (standard library only, Python 3.9)."""
import os
import re
import subprocess
import time
from datetime import datetime, timedelta, timezone

HOME = os.path.expanduser("~")
SHELLS = ("zsh", "bash", "sh", "fish", "tcsh", "ksh", "dash", "nu")


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, env=dict(os.environ, LC_ALL="C"))
    return r.stdout


def osa(script):
    """Run AppleScript in its own process. One retry if the target app briefly reports
    "not running" (-600), which happens now and then right after another app took focus."""
    for attempt in (1, 2):
        r = subprocess.run(["/usr/bin/osascript", "-e", script], capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout.rstrip("\n")
        if attempt == 1 and "(-600)" in r.stderr:
            time.sleep(0.7)
            continue
        raise RuntimeError(r.stderr.strip())


def as_str(s):
    """Quote a Python string as an AppleScript string literal."""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def app_running(process_name):
    """True if an app with this process name runs (asking the app itself would launch it)."""
    return process_name in [l.strip() for l in run(["/bin/ps", "-axco", "comm="]).splitlines()]


def tty_processes(tty):
    short = tty.replace("/dev/", "")
    out = run(["/bin/ps", "-t", short, "-o", "pid=,ppid=,stat=,etime=,command="])
    procs = []
    for line in out.splitlines():
        m = re.match(r"\s*(\d+)\s+(\d+)\s+(\S+)\s+(\S+)\s+(.*)$", line)
        if m:
            procs.append({"pid": int(m.group(1)), "ppid": int(m.group(2)), "stat": m.group(3),
                          "etime": m.group(4), "command": m.group(5)})
    return procs


def etime_to_start(etime):
    days = 0
    if "-" in etime:
        d, etime = etime.split("-", 1)
        days = int(d)
    parts = [int(x) for x in etime.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    h, m, s = parts
    secs = days * 86400 + h * 3600 + m * 60 + s
    return datetime.now(timezone.utc) - timedelta(seconds=secs)


def parse_ps_date(text):
    """'Sun Nov 29 16:31:59 2026' -> naive datetime, or None."""
    try:
        return datetime.strptime(" ".join(text.split()), "%a %b %d %H:%M:%S %Y")
    except (ValueError, AttributeError):
        return None


def proc_lstart(pid):
    """Start time of a process as naive local datetime, or None."""
    return parse_ps_date(run(["/bin/ps", "-o", "lstart=", "-p", str(pid)]))


def proc_cwd(pid):
    out = run(["/usr/sbin/lsof", "-a", "-p", str(pid), "-d", "cwd", "-Fn"])
    for line in out.splitlines():
        if line.startswith("n"):
            return line[1:]
    return None


def proc_open_files(pid):
    out = run(["/usr/sbin/lsof", "-a", "-p", str(pid), "-Fn"])
    return [line[1:] for line in out.splitlines() if line.startswith("n/")]


INTERPRETERS = ("node", "bun", "deno", "python", "python3", "env")


def command_names(cmd):
    """Program name of a command line; behind an interpreter also the script name.

    'node /path/to/codex' counts as codex, but 'vim codex' does not.
    """
    words = [os.path.basename(w.lstrip("-")) for w in cmd.split()[:2]]
    if len(words) == 2 and words[0] not in INTERPRETERS:
        words = words[:1]
    return words


def is_shell(cmd):
    words = cmd.split()
    return bool(words) and os.path.basename(words[0].lstrip("-")) in SHELLS


def short_path(path):
    if path and (path == HOME or path.startswith(HOME + "/")):
        return "~" + path[len(HOME):]
    return path
