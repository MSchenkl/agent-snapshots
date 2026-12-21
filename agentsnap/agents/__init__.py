"""Agent adapters. Each module offers NAME, LABEL, BINARIES, resolve(), resume_command().

resume_command(None) may return None: then a tab without a known session only opens a shell
in the folder.
"""
from .. import procs
from . import claude, codex, opencode

ALL = (claude, codex, opencode)
BY_NAME = {a.NAME: a for a in ALL}


def find(tty_procs):
    """-> (adapter, process) of the agent running on a tty, or (None, None).

    If an agent started child processes of the same name, the outermost one counts.
    """
    for adapter in ALL:
        hits = [p for p in tty_procs if any(n in adapter.BINARIES for n in procs.command_names(p["command"]))]
        if hits:
            pids = {p["pid"] for p in hits}
            top = [p for p in hits if p["ppid"] not in pids] or hits
            return adapter, top[0]
    return None, None
