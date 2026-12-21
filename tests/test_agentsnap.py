"""Tests for the parts that do not need open terminal windows.

Run with:  /usr/bin/python3 -m unittest discover -s tests -v
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agentsnap import agents, core, i18n, procs  # noqa: E402
from agentsnap.agents import claude, codex, opencode  # noqa: E402
from agentsnap.terminals import apple_terminal, iterm2  # noqa: E402

CLAUDE_ID = "11111111-2222-4333-8444-555555555555"
CODEX_ID = "aaaaaaaa-bbbb-7ccc-8ddd-eeeeeeeeeeee"
OC_ID = "ses_0123456789abcdefABCDEFghij"


class TempHome(unittest.TestCase):
    """Points every agent at an empty folder instead of the real home."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.saved = {k: os.environ.get(k) for k in
                      ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "XDG_DATA_HOME", "AGENT_SNAPSHOTS_DIR")}
        os.environ["CLAUDE_CONFIG_DIR"] = os.path.join(self.tmp, "claude")
        os.environ["CODEX_HOME"] = os.path.join(self.tmp, "codex")
        os.environ["XDG_DATA_HOME"] = os.path.join(self.tmp, "share")
        os.environ["AGENT_SNAPSHOTS_DIR"] = os.path.join(self.tmp, "data")
        opencode._TABLE = None
        opencode._LOG_CACHE = None
        i18n.set_language("en")

    def tearDown(self):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp)

    def write(self, rel, text):
        path = os.path.join(self.tmp, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path


class ClaudeTests(TempHome):
    def test_session_file_and_pid_reuse(self):
        self.write("claude/sessions/4711.json", json.dumps(
            {"pid": 4711, "sessionId": CLAUDE_ID, "cwd": "/work", "procStart": "Sun Nov 29 16:31:59 2026"}))
        same = datetime(2026, 11, 29, 16, 32, 1)
        self.assertEqual(claude.session_file(4711, same)["sessionId"], CLAUDE_ID)
        self.assertIsNone(claude.session_file(4711, same + timedelta(days=3)))  # other process, same pid
        self.assertIsNone(claude.session_file(4712, same))

    def test_start_time_in_utc_or_local(self):
        local = datetime(2026, 11, 29, 17, 31, 59)
        offset = local.astimezone().utcoffset()
        self.assertTrue(claude._same_start(local - offset, local))  # file written in UTC
        self.assertTrue(claude._same_start(local, local))           # file written in local time
        self.assertTrue(claude._same_start(None, local))

    def test_args_and_folder_encoding(self):
        self.assertEqual(claude.session_from_args("claude --resume " + CLAUDE_ID), CLAUDE_ID)
        self.assertEqual(claude.session_from_args("claude --session-id=" + CLAUDE_ID), CLAUDE_ID)
        self.assertIsNone(claude.session_from_args("claude"))
        self.assertEqual(claude.encode_dir("/Users/me/My Project_1.x"), "-Users-me-My-Project-1-x")

    def test_transcript_title_and_resume(self):
        self.assertEqual(claude.resume_command(CLAUDE_ID), "claude")  # no transcript, nothing to resume
        self.write("claude/projects/-work/%s.jsonl" % CLAUDE_ID,
                   json.dumps({"type": "user", "message": {"content": "Fix the tests\nplease"}}) + "\n" +
                   json.dumps({"type": "ai-title", "aiTitle": "Fix tests"}) + "\n")
        self.assertEqual(claude.newest_transcript("/work"), CLAUDE_ID)
        self.assertEqual(claude.session_title(CLAUDE_ID), "Fix tests")
        self.assertEqual(claude.resume_command(CLAUDE_ID), "claude --resume " + CLAUDE_ID)


class CodexTests(TempHome):
    def make_db(self):
        path = self.write("codex/state_5.sqlite", "")
        os.remove(path)
        con = sqlite3.connect(path)
        con.execute("create table threads (id text, cwd text, source text, archived int, updated_at_ms int, "
                    "name text, title text)")
        con.executemany("insert into threads values (?,?,?,?,?,?,?)", [
            (CODEX_ID, "/work", "cli", 0, 5000, None, "Say ok\nsecond line"),
            ("desktop-thread", "/work", "vscode", 0, 9000, None, "from the desktop app"),
            ("archived-thread", "/work", "cli", 1, 9500, None, "archived")])
        con.commit()
        con.close()
        return path

    def test_open_rollout_file(self):
        files = ["/Users/me/.codex/state_5.sqlite",
                 "/Users/me/.codex/sessions/2026/11/29/rollout-2026-11-29T17-55-39-%s.jsonl" % CODEX_ID]
        self.assertEqual(codex.session_from_files(files), CODEX_ID)
        self.assertIsNone(codex.session_from_files(files[:1]))

    def test_args(self):
        self.assertEqual(codex.session_from_args("codex resume " + CODEX_ID), CODEX_ID)
        self.assertEqual(codex.session_from_args("node /usr/bin/codex resume --all " + CODEX_ID), CODEX_ID)
        self.assertIsNone(codex.session_from_args("codex Say ok"))

    def test_newest_thread_skips_desktop_and_old(self):
        self.make_db()
        self.assertEqual(codex.newest_thread("/work", 0), CODEX_ID)
        self.assertIsNone(codex.newest_thread("/work", 6000))  # thread is older than the process
        self.assertIsNone(codex.newest_thread("/elsewhere", 0))
        self.assertEqual(codex.session_title(CODEX_ID), "Say ok")

    def test_resume(self):
        self.assertEqual(codex.resume_command(CODEX_ID), "codex resume " + CODEX_ID)
        self.assertEqual(codex.resume_command(None), "codex")


class OpencodeTests(TempHome):
    def test_log_of_older_versions(self):
        log = self.write("oc.log", "\n".join([
            'timestamp=2026-11-20T10:00:05Z level=INFO run=ab12 message="creating instance" directory=/work',
            'timestamp=2026-11-20T10:01:00Z level=INFO run=ab12 message=x session.id=ses_OLDOLDOLD01',
            'timestamp=2026-11-20T10:02:00Z level=INFO run=ab12 message=x session.id=ses_NEWNEWNEW02',
            'timestamp=2026-11-20T10:00:06Z level=INFO run=cd34 message="creating instance" directory=/other',
            'timestamp=2026-11-20T10:01:00Z level=INFO run=cd34 message=x session.id=ses_OTHEROTHER3']))
        runs = opencode.parse_log(log)
        start = datetime(2026, 11, 20, 10, 0, 0, tzinfo=timezone.utc)
        self.assertEqual(opencode.session_from_log(start, "/work", runs), "ses_NEWNEWNEW02")
        self.assertEqual(opencode.session_from_log(start, "/other", runs), "ses_OTHEROTHER3")
        self.assertIsNone(opencode.session_from_log(start + timedelta(minutes=5), "/work", runs))

    def test_log_nearest_run_without_session_gives_none(self):
        log = self.write("oc2.log", "\n".join([
            'timestamp=2026-12-21T06:17:01Z level=INFO run=aa message="creating instance" directory=/work',
            'timestamp=2026-12-21T06:17:02Z level=INFO run=aa message=x session.id=ses_OTHERTAB0001',
            'timestamp=2026-12-21T06:17:03Z level=INFO run=bb message="creating instance" directory=/work']))
        runs = opencode.parse_log(log)
        start = datetime(2026, 12, 21, 6, 17, 3, 800000, tzinfo=timezone.utc)
        self.assertIsNone(opencode.session_from_log(start, "/work", runs))

    def test_args(self):
        self.assertEqual(opencode.session_from_args("opencode -s " + OC_ID), OC_ID)
        self.assertEqual(opencode.session_from_args("opencode --session=" + OC_ID), OC_ID)
        self.assertIsNone(opencode.session_from_args("opencode"))

    def test_database_of_version_2(self):
        path = self.write("share/opencode/opencode.db", "")
        os.remove(path)
        con = sqlite3.connect(path)
        con.execute("create table session_v2 (id text, parent_id text, slug text, directory text, title text, "
                    "time_updated int, time_viewed int)")
        con.executemany("insert into session_v2 values (?,?,?,?,?,?,?)", [
            (OC_ID, None, "hidden-canyon", "/work", "Answer with ok", 5000, 7000),
            ("ses_OLDOLDOLD01", None, "old", "/work", "Old talk", 1000, None),
            ("ses_CHILDCHILD2", OC_ID, "child", "/work", "Subagent", 9000, 9000)])
        con.commit()
        con.close()
        self.assertEqual(opencode.session_table()[0], "session_v2")
        self.assertEqual(opencode.session_since("/work", 6000), OC_ID)      # viewed since the start
        self.assertIsNone(opencode.session_since("/work", 8000))           # subagent sessions do not count
        self.assertEqual(opencode.session_from_title("OC | Answer with…", "/work"), OC_ID)
        self.assertEqual(opencode.session_info(OC_ID), ("Answer with ok", "/work"))


class SwitchedSessionTests(TempHome):
    """Issue #1: sessions switched inside a running opencode must be saved, not the start session,
    and two tabs in one folder must not get the same session."""
    A, B, C, D = ("ses_AAAAAAAAAAAA", "ses_BBBBBBBBBBBB", "ses_CCCCCCCCCCCC", "ses_DDDDDDDDDDDD")

    def setUp(self):
        super().setUp()
        now = int(datetime.now(timezone.utc).timestamp() * 1000)
        m = 60 * 1000
        path = os.path.join(self.tmp, "share/opencode/opencode.db")
        os.makedirs(os.path.dirname(path))
        con = sqlite3.connect(path)
        con.execute("create table session_v2 (id text, parent_id text, slug text, directory text, title text, "
                    "time_updated int, time_viewed int, time_archived int)")
        con.executemany("insert into session_v2 values (?,?,?,?,?,?,?,?)", [
            (self.A, None, "a", "/work", "Start of tab 1", now - 60 * m, now - 29 * m, None),  # opened at restore
            (self.B, None, "b", "/work", "Switched to in tab 1", now - 90 * m, now - 5 * m, None),
            (self.C, None, "c", "/work", "Tab 2", now - 29 * m, now - 29 * m, None),
            (self.D, None, "d", "/work", "Archived", now - 1 * m, now - 1 * m, now)])
        con.commit()
        con.close()
        # both tabs were restored 30 minutes ago with -s
        self.ttys = {"t1": "opencode -s " + self.A, "t2": "opencode -s " + self.C, "t3": "opencode"}
        self.real = (procs.tty_processes, procs.proc_cwd)
        procs.tty_processes = lambda tty: [
            {"pid": 1, "ppid": 0, "stat": "S", "etime": "05:00", "command": "-zsh"},
            {"pid": 2, "ppid": 1, "stat": "S+", "etime": "30:00", "command": self.ttys[tty]}]
        procs.proc_cwd = lambda pid: "/work"

    def tearDown(self):
        procs.tty_processes, procs.proc_cwd = self.real
        super().tearDown()

    def build(self, *ttys):
        win = {"terminal": "iterm2", "bounds": [0, 0, 1, 1], "profile": "", "tabs": [{"tty": t, "name": ""} for t in ttys]}
        return core.build_windows("1", [win])[0]["tabs"]

    def test_session_switched_after_restore_is_saved(self):
        tabs = self.build("t1", "t2")
        self.assertEqual([t["session_id"] for t in tabs], [self.B, self.C])
        self.assertEqual(tabs[0]["session_title"], "Switched to in tab 1")
        self.assertNotIn("_start_ms", tabs[0])

    def test_no_session_twice(self):
        self.ttys["t2"] = "opencode -s " + self.A  # two tabs claim the same start session
        ids = [t["session_id"] for t in self.build("t1", "t2")]
        self.assertEqual(len(set(ids)), 2, ids)

    def test_tab_without_hint_takes_an_unclaimed_session(self):
        ids = [t["session_id"] for t in self.build("t1", "t2", "t3")]
        self.assertEqual(len(set(i for i in ids if i)), len([i for i in ids if i]), ids)
        self.assertNotIn(self.D, ids)  # archived sessions are never picked


class OldDatabaseTests(TempHome):
    """opencode 1.x: table `session` without time_viewed. Four tabs of one folder, seen on 2026-12-21:
    tab 1 switched to a new session, tabs 2 to 4 kept their start sessions (tab 4 was idle),
    and the folder holds more sessions of closed tabs."""
    G, W, E, P, NEW, OLD1, OLD2 = ("ses_GREETING0001", "ses_WIKI00000002", "ses_FUHRPARK0003", "ses_PDMFILM00004",
                                    "ses_NEWSESSION005", "ses_CLOSEDGREET06", "ses_CLOSEDEFU0007")
    H = 3600 * 1000

    def setUp(self):
        super().setUp()
        now = int(datetime.now(timezone.utc).timestamp() * 1000)
        h = self.H
        path = os.path.join(self.tmp, "share/opencode/opencode.db")
        os.makedirs(os.path.dirname(path))
        con = sqlite3.connect(path)
        con.execute("create table session (id text, parent_id text, slug text, directory text, title text, "
                    "time_updated int, time_archived int)")
        con.executemany("insert into session values (?,?,?,?,?,?,?)", [
            (self.G, None, "g", "/work", "Greeting", now - int(5.4 * h), None),      # tab 1 start, used, then left
            (self.NEW, None, "n", "/work", "New session", now - 1000, None),         # tab 1 now
            (self.W, None, "w", "/work", "WIKI", now - 60000, None),                 # tab 2
            (self.E, None, "e", "/work", "EG.Fuhrpark", now - int(0.8 * h), None),   # tab 3
            (self.P, None, "p", "/work", "PDM film", now - int(5.8 * h), None),      # tab 4, idle since before start
            (self.OLD1, None, "o1", "/work", "Greeting (closed)", now - int(4 * h), None),
            (self.OLD2, None, "o2", "/work", "Frage (closed)", now - int(5.3 * h), None)])
        con.commit()
        con.close()
        self.procs = {"t1": ("05:43:25", self.G), "t2": ("05:22:24", self.W),
                      "t3": ("45:49", self.E), "t4": ("05:43:20", self.P)}
        self.real = (procs.tty_processes, procs.proc_cwd)
        procs.tty_processes = lambda tty: [
            {"pid": 1, "ppid": 0, "stat": "S", "etime": "05:00", "command": "-zsh"},
            {"pid": 2, "ppid": 1, "stat": "S+", "etime": self.procs[tty][0],
             "command": "opencode -s " + self.procs[tty][1]}]
        procs.proc_cwd = lambda pid: "/work"

    def tearDown(self):
        procs.tty_processes, procs.proc_cwd = self.real
        super().tearDown()

    def build(self):
        win = {"terminal": "iterm2", "bounds": [0, 0, 1, 1], "profile": "",
               "tabs": [{"tty": t, "name": ""} for t in ("t1", "t2", "t3", "t4")]}
        return core.build_windows("1", [win])[0]["tabs"]

    def test_idle_tab_keeps_its_session(self):
        ids = [t["session_id"] for t in self.build()]
        self.assertEqual(ids, [self.NEW, self.W, self.E, self.P])

    def test_no_closed_session_is_handed_out(self):
        ids = [t["session_id"] for t in self.build()]
        self.assertNotIn(self.OLD1, ids)
        self.assertNotIn(self.OLD2, ids)


class CoreTests(TempHome):
    V1 = {"name": "Old", "created": "2026-11-01T10:00:00+01:00", "updated": "2026-11-01T10:00:00+01:00",
          "windows": [{"bounds": [0, 25, 800, 600], "profile": "Basic", "tabs": [
              {"kind": "opencode", "dir": "/tmp", "session_id": OC_ID, "session_title": "Talk", "matched_by": "log"},
              {"kind": "shell", "dir": "/tmp", "command": None}]}]}

    def test_old_snapshot_format_is_read(self):
        d = core.upgrade(json.loads(json.dumps(self.V1)))
        self.assertEqual(d["version"], 2)
        self.assertEqual(d["windows"][0]["terminal"], "apple_terminal")
        tab = d["windows"][0]["tabs"][0]
        self.assertEqual((tab["kind"], tab["agent"], tab["guessed"]), ("agent", "opencode", False))

    def test_tab_commands(self):
        self.assertEqual(core.tab_command({"kind": "shell", "dir": "/tmp"}), "cd /tmp")
        self.assertEqual(core.tab_command({"kind": "agent", "agent": "codex", "dir": "/tmp", "session_id": CODEX_ID}),
                         "cd /tmp && codex resume " + CODEX_ID)
        self.assertEqual(core.tab_command({"kind": "agent", "agent": "opencode", "dir": "/tmp", "session_id": OC_ID}),
                         "cd /tmp && opencode -s " + OC_ID)
        # without a session no bare `opencode`: it would create an empty session (issue #1)
        self.assertIsNone(opencode.resume_command(None))
        self.assertEqual(core.tab_command({"kind": "agent", "agent": "opencode", "dir": "/tmp", "session_id": None}),
                         "cd /tmp")
        self.assertIn("only a shell", core.tab_label({"kind": "agent", "agent": "opencode", "dir": "/tmp"}))
        self.assertIn("starts fresh", core.tab_label({"kind": "agent", "agent": "codex", "dir": "/tmp"}))
        gone = core.tab_command({"kind": "shell", "dir": "/no/such/folder"})
        self.assertEqual(gone, "cd " + procs.HOME)  # a folder that vanished falls back to home

    def test_restore_script_compiles(self):
        d = core.upgrade(json.loads(json.dumps(self.V1)))
        d["windows"].append({"terminal": "iterm2", "bounds": [10, 30, 900, 700], "profile": 'My "Pro"',
                             "tabs": [{"kind": "shell", "dir": "/tmp"}, {"kind": "shell", "dir": "/tmp"}]})
        real = iterm2.installed
        iterm2.installed = lambda: True
        try:
            script = core.restore_script(d)
        finally:
            iterm2.installed = real
        self.assertIn("opencode -s " + OC_ID, script)
        self.assertIn("on atNewTab", script)
        self.assertIn("create tab with", script)
        if os.path.exists("/usr/bin/osacompile") and os.path.isdir("/Applications/iTerm.app"):
            src = self.write("plan.applescript", script)
            r = subprocess.run(["/usr/bin/osacompile", "-o", os.path.join(self.tmp, "plan.scpt"), src],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_restore_in_another_terminal(self):
        d = core.upgrade(json.loads(json.dumps(self.V1)))  # saved in Apple Terminal, profile "Basic"
        real = iterm2.installed
        iterm2.installed = lambda: True
        try:
            same = core.restore_script(d)
            moved = core.restore_script(d, "iterm2")
            self.assertEqual(core.restore_script(d, "saved"), same)
            self.assertIn("atNewWindow", same)
            self.assertIn('"Basic"', same)
            self.assertIn("create window with default profile", moved)
            self.assertNotIn("atNewWindow", moved)
            self.assertNotIn("Basic", moved)  # a profile only fits the terminal it was saved in
            self.assertIn("opencode -s " + OC_ID, moved)
            d["windows"][0]["terminal"], d["windows"][0]["profile"] = "iterm2", "Default"
            back = core.restore_script(d, "apple_terminal")
            self.assertIn('atNewWindow("cd /tmp && opencode -s %s", {0, 25, 800, 600}, "")' % OC_ID, back)
            with self.assertRaises(core.Problem):
                core.restore_script(d, "xterm")
        finally:
            iterm2.installed = real

    def test_terminal_choices(self):
        d = core.upgrade(json.loads(json.dumps(self.V1)))
        real = iterm2.installed
        try:
            iterm2.installed = lambda: True
            self.assertEqual(core.terminal_choices(d), [("apple_terminal", "Apple Terminal (as saved)", True),
                                                        ("iterm2", "iTerm2", False)])
            d["windows"].append({"terminal": "iterm2", "bounds": [1, 2, 3, 4], "tabs": [{"kind": "shell", "dir": "/tmp"}]})
            self.assertEqual([(c[0], c[2]) for c in core.terminal_choices(d)],
                             [("saved", True), ("apple_terminal", False), ("iterm2", False)])
            iterm2.installed = lambda: False
            del d["windows"][0]  # only an iTerm2 window left, but iTerm2 is gone
            self.assertEqual(core.terminal_choices(d), [("apple_terminal", "Apple Terminal", True)])
        finally:
            iterm2.installed = real

    def test_report_and_labels(self):
        self.assertEqual(core.restore_report("A", "1\t0\t"), "Restored: A (1 tab).")
        self.assertIn("Accessibility", core.restore_report("A", "3\t2\tboom"))
        tab = {"kind": "agent", "agent": "codex", "dir": "/tmp", "session_id": CODEX_ID,
               "session_title": "Say ok", "guessed": True}
        self.assertEqual(core.tab_label(tab), "Codex: Say ok (aaaaaaaa-bbbb-7c) [guessed]")
        i18n.set_language("de")
        self.assertIn("[geschätzt]", core.tab_label(tab))

    def test_snapshot_commands(self):
        core.write(core.snap_path("Old"), self.V1)
        self.assertEqual(core.load("Old")["version"], 2)
        core.cmd_rename("Old", "New")
        self.assertTrue(os.path.exists(core.snap_path("New")))
        with self.assertRaises(core.Problem):
            core.load("Old")
        with self.assertRaises(core.Problem):
            core.snap_path("../evil")


class SelectionTests(unittest.TestCase):
    """Issue #1: windows with agents must not drop out of a snapshot without a word."""
    AGENT = [{"pid": 2, "ppid": 1, "stat": "S", "etime": "01:00", "command": "-zsh"},
             {"pid": 3, "ppid": 2, "stat": "S+", "etime": "00:30", "command": "opencode"}]
    SHELL = AGENT[:1]

    def setUp(self):
        i18n.set_language("en")
        self.real = procs.tty_processes
        procs.tty_processes = lambda tty: self.AGENT if tty.startswith("a") else self.SHELL
        del iterm2.PROBLEMS[:]

    def tearDown(self):
        procs.tty_processes = self.real
        del iterm2.PROBLEMS[:]

    @staticmethod
    def win(*ttys):
        return {"terminal": "iterm2", "tabs": [{"tty": t, "name": ""} for t in ttys]}

    def test_every_window_with_an_agent_is_ticked(self):
        wins = [self.win("s1"), self.win("a1", "a2", "s2"), self.win("a3")]
        self.assertEqual(core.preselect(wins), [2, 3])
        self.assertEqual(core.preselect([self.win("s1"), self.win("s2")]), [1])
        self.assertEqual(core.preselect([]), [])

    def test_left_out_agents_and_unreadable_windows_are_named(self):
        wins = [self.win("a1", "a2"), self.win("a3"), self.win("s1")]
        self.assertEqual(core.selection_notes("1,2,3", wins), [])
        self.assertEqual(core.selection_notes("1", wins), ["Window 2 (iTerm2) is not included, but has 1 running agent."])
        iterm2.parse_rows("!\x1f2\x1fCan't get bounds of window 2.\n")
        self.assertIn("could not be read", core.selection_notes("1,2", wins)[0])
        self.assertIn("Note:", core.with_notes("x", ["y"]))
        self.assertEqual(core.with_notes("x", []), "x")

    def test_iterm2_rows_and_problems(self):
        rows = iterm2.parse_rows("7\x1f0,0,800,600\x1f1\x1f/dev/ttys001\x1fzsh\x1fDefault\n"
                                 "!\x1f2\x1fboom\n")
        self.assertEqual([r["tty"] for r in rows], ["/dev/ttys001"])
        self.assertEqual(iterm2.PROBLEMS, [("iTerm2", "2", "boom")])


class TerminalTests(unittest.TestCase):
    def rows(self):
        return [{"window_id": 7, "bounds": [0, 0, 800, 600], "tty": "/dev/ttys002", "title": "", "profile": "Basic",
                 "window_name": "beta — zsh"},
                {"window_id": 3, "bounds": [0, 0, 800, 600], "tty": "/dev/ttys001", "title": "", "profile": "Basic",
                 "window_name": "alpha — zsh"},
                {"window_id": 5, "bounds": [900, 0, 1700, 600], "tty": "/dev/ttys003", "title": "X", "profile": "Pro",
                 "window_name": "gamma — zsh"}]

    def test_tabs_with_same_bounds_are_one_window(self):
        groups = apple_terminal.group_rows(self.rows())
        self.assertEqual([len(g["tabs"]) for g in groups], [2, 1])
        self.assertEqual([t["tty"] for t in groups[0]["tabs"]], ["/dev/ttys001", "/dev/ttys002"])  # order of opening

    def test_visible_tab_order_wins(self):
        groups = apple_terminal.group_rows(self.rows(), [["beta — zsh", "alpha — zsh"]])
        self.assertEqual([t["tty"] for t in groups[0]["tabs"]], ["/dev/ttys002", "/dev/ttys001"])

    def test_tab_bar_titles_with_full_paths(self):
        names = ["website — ✳ plan — helper ◂ claude — 126×68",
                 "research — ✳ review — helper ◂ claude — 126×68",
                 "research — ✳ count — helper ◂ claude --resume f32e — 126×68",
                 "video — ✳ update — helper ◂ claude — 126×68"]
        rows = [{"window_id": i, "bounds": [0, 0, 800, 600], "tty": "/dev/ttys00%d" % i, "title": "",
                 "profile": "Basic", "window_name": n} for i, n in enumerate(names)]
        bar = ["/Users/me/Documents/website — ✳ plan — helper ◂ claude",
               "~/Documents/Filme/video — ✳ update — helper ◂ claude",
               "~/Documents/research — ✳ review — helper ◂ claude",
               "~/Documents/research — ✳ count — helper ◂ claude --resume f32e"]
        groups = apple_terminal.group_rows(rows, [bar])
        self.assertEqual([t["tty"][-1] for t in groups[0]["tabs"]], ["0", "3", "1", "2"])

    def test_agent_detection(self):
        tty = [{"pid": 1, "ppid": 0, "stat": "Ss", "etime": "01:00", "command": "login -pf me"},
               {"pid": 2, "ppid": 1, "stat": "S", "etime": "01:00", "command": "-zsh"},
               {"pid": 3, "ppid": 2, "stat": "S+", "etime": "00:30", "command": "node /opt/bin/codex resume x"},
               {"pid": 4, "ppid": 3, "stat": "S+", "etime": "00:20", "command": "codex helper"}]
        adapter, proc = agents.find(tty)
        self.assertEqual((adapter.NAME, proc["pid"]), ("codex", 3))
        self.assertEqual(agents.find(tty[:2]), (None, None))
        editor = tty[:2] + [{"pid": 5, "ppid": 2, "stat": "S+", "etime": "00:10", "command": "vim codex"}]
        self.assertEqual(agents.find(editor), (None, None))  # a file named like an agent is no agent


class TextTests(unittest.TestCase):
    def test_both_languages_are_complete(self):
        for key, pair in i18n.TEXTS.items():
            self.assertEqual(len(pair), 2, key)
            self.assertTrue(pair[0] and pair[1], key)
            self.assertEqual(pair[0].count("%"), pair[1].count("%"), key)


if __name__ == "__main__":
    unittest.main()
